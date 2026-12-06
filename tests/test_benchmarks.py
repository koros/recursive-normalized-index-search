import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from benchmarks.algorithms import algorithms, binary_search, interpolation_search
from benchmarks.datasets import DISTRIBUTIONS, dataset, workloads


@given(st.lists(st.integers(), max_size=80), st.integers())
def test_python_search_oracles(values, key):
    ordered = sorted(values)
    assert binary_search(ordered, key) == (key in values)
    assert interpolation_search(ordered, key) == (key in values)


@pytest.mark.parametrize(
    "distribution", [d for d in DISTRIBUTIONS if d != "timestamps"]
)
def test_datasets_and_workloads(distribution):
    values, metadata = dataset(50, distribution, 42)
    assert (values, metadata) == dataset(50, distribution, 42)
    assert metadata["n"] == len(values) == 50
    queries = workloads(values, 30, 43)
    for algorithm in algorithms(max_buckets=16):
        index = algorithm.build(values)
        for kind, keys in queries.items():
            assert all(algorithm.lookup(index, key) == (kind == "hits") for key in keys)
    assert all(min(values) <= k <= max(values) for k in queries["in_range_misses"])


def test_dense_and_singleton_misses():
    assert workloads([1, 2, 3], 10, 1)["in_range_misses"] == []
    assert workloads([1], 10, 1)["in_range_misses"] == []


def test_timestamp_snapshot(tmp_path):
    path = tmp_path / "snapshot.geojson"
    path.write_text(
        json.dumps({"features": [{"properties": {"time": t}} for t in [10, 20, 20]]})
    )
    values, meta = dataset(100, "timestamps", 42, path)
    assert sorted(values) == [10, 20, 20]
    assert meta["n"] == 3
    assert meta["available_n"] == 3
    assert meta["source_sha256"]


def test_harness_schema_and_correctness():
    from benchmarks.harness import percentiles, run

    result = run(
        dict(
            n=20,
            queries=6,
            trials=2,
            warmup=1,
            alpha=1,
            max_depth=4,
            max_buckets=16,
            seed=42,
            distribution="uniform",
            timestamps="unused",
        )
    )
    assert len(result["trials"]) == 10
    assert result["environment"]["source_sha256"]
    assert percentiles([1, 2, 3, 4, 5]) == {"p50": 3, "p95": 5, "p99": 5}
    assert percentiles([]) is None
    for row in result["trials"]:
        assert row["build_ns"] > 0
        for kind, lookup in row["lookups"].items():
            assert lookup["hits"] == (6 if kind == "hits" else 0)
            assert len(lookup["latency_samples_ns"]) == 6
            assert lookup["latency_ns"]["p50"] <= lookup["latency_ns"]["p99"]
    for samples in result["allocations"].values():
        assert len(samples) == 2
        assert all(s["peak_bytes"] >= s["retained_bytes"] >= 0 for s in samples)


@pytest.mark.parametrize("field", ["n", "queries", "trials", "warmup"])
def test_harness_invalid_sizes(field):
    from benchmarks.harness import run

    config = dict(
        n=20,
        queries=6,
        trials=2,
        warmup=1,
        alpha=1,
        max_depth=4,
        max_buckets=16,
        seed=42,
        distribution="uniform",
        timestamps="unused",
    )
    config[field] = 0
    with pytest.raises(ValueError):
        run(config)


def test_huge_integer_searches():
    values = sorted([-(10**1000), 0, 0, 1, 10**1000])
    for key in [-(10**1000) - 1, -(10**1000), -1, 0, 1, 2, 10**1000, 10**1000 + 1]:
        assert interpolation_search(values, key) == (key in values)
        assert binary_search(values, key) == (key in values)


def test_plot_collection_and_configuration_guard(tmp_path):
    from benchmarks.harness import run
    from benchmarks.plot import collect

    config = dict(
        n=3,
        queries=2,
        trials=1,
        warmup=1,
        alpha=1,
        max_depth=4,
        max_buckets=16,
        seed=42,
        distribution="sequential",
        timestamps="unused",
    )
    result = run(config)
    path = tmp_path / "result.json"
    path.write_text(json.dumps(result))
    groups = collect([path])
    assert ("sequential", "build_ms") in groups
    assert ("sequential", "in_range_misses_batch_ns") not in groups
    assert len(groups[("sequential", "hits_p99_ns")]) == 5
    result["config"]["alpha"] = 2
    other = tmp_path / "other.json"
    other.write_text(json.dumps(result))
    with pytest.raises(ValueError, match="Cannot combine"):
        collect([path, other])


def test_archived_timestamp_provenance():
    import hashlib

    from benchmarks.datasets import DEFAULT_TIMESTAMPS

    manifest = json.loads(
        DEFAULT_TIMESTAMPS.with_suffix(".provenance.json").read_text()
    )
    assert (
        hashlib.sha256(DEFAULT_TIMESTAMPS.read_bytes()).hexdigest()
        == manifest["sha256"]
    )
    values, metadata = dataset(10000, "timestamps", 42)
    assert len(values) == manifest["records"] == metadata["available_n"]
    assert min(values) == manifest["minimum_epoch_ms"]
    assert max(values) == manifest["maximum_epoch_ms"]


@given(st.lists(st.integers(), max_size=80))
def test_recursive_distribution_sort(values):
    from benchmarks.algorithms import recursive_distribution_sort

    assert recursive_distribution_sort(values, max_depth=4, max_buckets=4) == sorted(
        values
    )
    assert recursive_distribution_sort(values, max_depth=0) == sorted(values)


def test_experimental_harness():
    from benchmarks.harness import run

    config = dict(
        n=12,
        queries=4,
        trials=1,
        warmup=1,
        alpha=1,
        max_depth=4,
        max_buckets=8,
        seed=42,
        distribution="adversarial",
        timestamps="unused",
        experimental=True,
        segments=4,
    )
    result = run(config)
    assert len(result["trials"]) == 11
    assert len(result["mapping_diagnostics"]) == 6
    for name, samples in result["mapping_diagnostics"].items():
        assert samples[0]["root_model_latency_ns"]["p50"] >= 0
        assert len(samples[0]["root_model_samples_ns"]) == 12
        if name != "rnis":
            assert samples[0]["stats"]["model_selection_ns"] > 0
    for row in result["trials"]:
        if row["stats"]:
            assert row["stats"]["bucket_occupancy_histogram"]


def test_retained_allocations_exclude_transient_cycles():
    from benchmarks.algorithms import Algorithm
    from benchmarks.harness import allocation_measurement

    def build(values):
        scratch = [bytearray(1_000_000)]
        scratch.append(scratch)
        return list(values)

    algorithm = Algorithm(
        "transient", "test allocation protocol", build, lambda a, k: k in a
    )
    memory = allocation_measurement(algorithm, [0])
    assert memory["peak_bytes"] >= 1_000_000
    assert memory["retained_bytes"] < 10_000

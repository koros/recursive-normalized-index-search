import json
import shutil
import subprocess

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from benchmarks.native import (
    MAX_KEY,
    MIN_KEY,
    encode_input,
    fixed_width_dataset,
    fixed_width_workloads,
)
from benchmarks.native_build import build_targets
from rnis import RNIS


@pytest.fixture(scope="module")
def native():
    if not (shutil.which("clang++") or shutil.which("g++")):
        pytest.skip(
            "C++17 compiler is unavailable; native CI makes this check mandatory"
        )
    return build_targets(("probe", "tests", "tests_scalar"))


def test_native_oracle_executables(native):
    for name in ["tests", "tests_scalar"]:
        subprocess.run([native["binaries"][name]["path"]], check=True)


@settings(max_examples=60, deadline=None)
@given(
    values=st.lists(st.integers(MIN_KEY, MAX_KEY), max_size=80),
    probes=st.lists(st.integers(MIN_KEY, MAX_KEY), max_size=20),
    alpha=st.sampled_from([0.25, 1.0, 2.0]),
    depth=st.sampled_from([0, 1, 4, 32]),
    buckets=st.sampled_from([2, 16, 256]),
)
def test_native_python_count_and_path_parity(
    native, values, probes, alpha, depth, buckets
):
    queries = [MIN_KEY, MAX_KEY, 0, *values, *probes]
    payload = (
        f"{len(values)} {len(queries)} {alpha} {depth} {buckets}\n"
        + " ".join(map(str, values + queries))
        + "\n"
    )
    output = subprocess.check_output(
        [native["binaries"]["probe"]["path"]], input=payload, text=True
    )
    reference = RNIS(values, alpha, depth, buckets)
    rows = [list(map(int, row.split())) for row in output.splitlines()]
    assert len(rows) == len(queries)
    for key, (count, steps, scalar_count, simd_count) in zip(queries, rows):
        assert (count, steps) == reference.search(key)
        assert scalar_count == simd_count == count


def test_native_fixed_width_boundaries():
    values, metadata = fixed_width_dataset(20, "adversarial64", 42)
    assert MAX_KEY in values and metadata["distribution"] == "adversarial64"
    queries = fixed_width_workloads(values, 10, 43)
    assert all(MIN_KEY <= key <= MAX_KEY for keys in queries.values() for key in keys)
    assert queries["in_range_misses"]
    assert (
        fixed_width_workloads([MIN_KEY, MAX_KEY], 10, 42)["out_of_range_misses"] == []
    )
    with pytest.raises(ValueError):
        fixed_width_dataset(20, "adversarial", 42)
    with pytest.raises(ValueError):
        encode_input(
            [MAX_KEY + 1],
            {name: [] for name in ["hits", "out_of_range_misses", "in_range_misses"]},
        )


def test_native_benchmark_and_memory_protocol(native):
    from benchmarks.native import run

    config = dict(
        n=12,
        queries=4,
        trials=1,
        warmup=1,
        seed=42,
        alpha=1.0,
        max_depth=1,
        max_buckets=2,
        distribution="uniform",
        timestamps="unused",
    )
    result, payload = run(config)
    assert len(result["trials"]) == 8
    assert result["input_sha256"] and payload
    for row in result["trials"]:
        assert row["build_ns"] > 0
        assert list(row["lookups"]) == row["workload_order"]
        assert row["native_clock"]["is_steady"]
        assert row["simd_backend"] in ["NEON-128", "SSE2-128", "scalar-fallback"]
        assert row["lookups"]["hits"]["hits"] == 4
        assert row["lookups"]["out_of_range_misses"]["hits"] == 0
        assert len(row["lookups"]["hits"]["latency_samples_ns"]) == 4
        json.dumps(row)
    assert (
        "-DRNIS_TRACK_ALLOCATIONS"
        not in result["native_build"]["binaries"]["bench"]["flags"]
    )
    assert (
        "-DRNIS_TRACK_ALLOCATIONS"
        in result["native_build"]["binaries"]["memory"]["flags"]
    )
    for samples in result["allocations"].values():
        assert samples[0]["peak_bytes"] >= samples[0]["retained_bytes"] > 0


def test_callgrind_parser(tmp_path):
    from benchmarks.native_profile import parse_profile

    path = tmp_path / "profile"
    path.write_text("events: Ir Dr D1mr\nsummary: 100 50 2\n")
    assert parse_profile(path) == {"Ir": 100, "Dr": 50, "D1mr": 2}
    path.write_text("events: Ir Dr\nsummary: 100 2 3\n")
    with pytest.raises(ValueError):
        parse_profile(path)


def test_callgrind_reset_summary_and_trailing_zeros(tmp_path):
    from benchmarks.native_profile import parse_profile

    path = tmp_path / "profile"
    path.write_text("events: Ir Dr Bim\nsummary: 0\ntotals: 100 50\n")
    assert parse_profile(path) == {"Ir": 100, "Dr": 50, "Bim": 0}


def test_native_geometric_chain(native):
    values = [3**i for i in range(40)]
    assert values[-1] <= MAX_KEY
    payload = "40 40 1 32 2\n" + " ".join(map(str, values + values)) + "\n"
    output = subprocess.check_output(
        [native["binaries"]["probe"]["path"]], input=payload, text=True
    )
    reference = RNIS(values, max_depth=32, max_buckets=2)
    assert reference.stats()["depth"] == 32
    assert reference.stats()["fallbacks"] == 1
    for key, row in zip(values, output.splitlines()):
        count, steps, scalar, simd = map(int, row.split())
        assert (count, steps) == reference.search(key)
        assert scalar == simd == count == 1

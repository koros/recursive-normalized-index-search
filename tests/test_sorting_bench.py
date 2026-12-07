import json
import subprocess

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from benchmarks.sorting_bench import ALGORITHMS, ORDERS, run, sorting_dataset, worker
from benchmarks.sorting_references import (
    REFERENCES,
    ReferenceLimitError,
    quick_sort,
    radix_sort,
)


@pytest.mark.parametrize("name", list(REFERENCES))
@settings(max_examples=60, deadline=None)
@given(values=st.lists(st.integers(-(10**30), 10**30), max_size=100))
def test_reference_oracles(name, values):
    before = list(values)
    assert REFERENCES[name](values) == sorted(values)
    assert values == before


@pytest.mark.parametrize(
    "distribution",
    ["uniform", "gaussian", "exponential", "clustered", "duplicates", "adversarial"],
)
@pytest.mark.parametrize("order", ORDERS)
def test_reproducible_dataset_dimensions(distribution, order):
    values, meta = sorting_dataset(101, distribution, 17, order)
    assert (values, meta) == sorting_dataset(101, distribution, 17, order)
    original, _ = sorting_dataset(101, distribution, 17)
    assert sorted(values) == sorted(original)
    assert meta["minimum"] == min(values) and meta["maximum"] == max(values)
    assert 0 <= meta["duplicate_ratio"] < 1
    if order == "ascending":
        assert values == sorted(values)
    if order == "descending":
        assert values == sorted(values, reverse=True)


def config():
    return dict(
        n=20,
        distribution="uniform",
        order="random",
        seed=42,
        trials=1,
        warmup=1,
        timeout=20,
        alpha=1,
        max_depth=32,
    )


def test_runner_validated_timings_memory_and_metrics():
    result = run(config())
    assert {r["name"] for r in result["trials"]} == set(ALGORITHMS)
    for row in result["trials"]:
        assert row["status"] == "ok" and row["correctness"]
        assert row["execution_ns"] > 0 and row["copy_ns"] >= 0
        assert row["peak_bytes"] >= row["retained_bytes"] >= 0
        assert row["output_sha256"] == result["expected_output_sha256"]
        assert row["comparison_count"] is None
        if row["name"].startswith("rnis_"):
            assert row["metrics"]["completed"] and row["instrumentation_ns"] > 0
        else:
            assert row["metrics"] is None


def test_worker_guard_is_not_ranked_as_zero_time():
    base = worker(
        dict(
            values=[3, 1], name="rnis_baseline", warmup=1, sort_config=dict(max_depth=0)
        )
    )
    assert base["status"] == "skipped" and base["execution_ns"] is None
    with pytest.raises(ReferenceLimitError):
        radix_sort([0, 10**1000])
    with pytest.raises(ReferenceLimitError):
        quick_sort([0] * 20001)


def test_resource_and_timeout_records(monkeypatch):
    monkeypatch.setattr("benchmarks.sorting_bench.environment", lambda: {})
    for n in (0, 100001):
        with pytest.raises(ValueError):
            sorting_dataset(n, "uniform", 42)
    with pytest.raises(ValueError):
        sorting_dataset(10, "uniform", 42, "unknown")
    with pytest.raises(ValueError):
        run(dict(config(), trials=0))

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("worker", 1)

    monkeypatch.setattr(subprocess, "run", timeout)
    result = run(config())
    assert all(
        r["status"] == "timeout" and r["execution_ns"] is None for r in result["trials"]
    )


def test_worker_errors_stay_errors(monkeypatch):
    monkeypatch.setattr("benchmarks.sorting_bench.environment", lambda: {})

    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "worker", stderr="Injected error")

    monkeypatch.setattr(subprocess, "run", fail)
    result = run(config())
    assert all(
        r["status"] == "error" and not r["correctness"] for r in result["trials"]
    )
    assert json.dumps(result)

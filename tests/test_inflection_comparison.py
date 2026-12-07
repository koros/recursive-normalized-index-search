import copy
import json
import subprocess

import pytest

from benchmarks.datasets import digest
from benchmarks.inflection_build import build_info, node_command
from benchmarks.inflection_comparison import (
    JS_NAMES,
    NAMES,
    PORT,
    native_worker,
    plan,
    summary,
)
from benchmarks.sorting_bench import run


def test_plan_retains_comparison_inputs_and_adds_only_python_v5():
    from benchmarks.sorting_comparison import plan as original

    for current, previous in zip(plan(), original()):
        assert {k: v for k, v in current.items() if k != "algorithms"} == {
            k: v for k, v in previous.items() if k != "algorithms"
        }
        assert current["algorithms"] == [*previous["algorithms"], PORT]
    assert len(NAMES) == 11 and len(JS_NAMES) == 6


def test_python_worker_registry_accepts_labeled_port():
    record = run(
        dict(
            n=20,
            distribution="uniform",
            order="random",
            seed=42,
            trials=1,
            warmup=1,
            timeout=30,
            alpha=1,
            max_depth=32,
            algorithms=[PORT],
        )
    )
    row = record["trials"][0]
    assert row["name"] == PORT and row["status"] == "ok"
    assert row["output_sha256"] == record["expected_output_sha256"]


@pytest.fixture(scope="module")
def build():
    try:
        node_command()
    except (FileNotFoundError, ValueError):
        pytest.skip("Optional Node >=20 unavailable")
    return build_info()


def test_native_timing_output_validation_and_guards(build):
    values = [4, 1, 3, 1, -8]
    for version in range(6):
        row = native_worker(values, version, build)
        assert row["status"] == "ok" and row["execution_ns"] > 0
        assert row["output_sha256"] == digest(sorted(values))
        assert row["memory_bytes"] is None and row["node"] == build["node_version"]
    assert native_worker([0, 10**100], 5, build)["status"] == "skipped"
    assert native_worker(list(range(2001)), 1, build)["status"] == "skipped"
    with pytest.raises(ValueError, match="adapter changed"):
        native_worker(values, 5, dict(build, javascript_sha256="0" * 64))


def test_native_timeouts_and_errors_are_not_ranked(monkeypatch, build):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("node", 1)

    monkeypatch.setattr(subprocess, "run", timeout)
    assert native_worker([1], 5, build)["status"] == "timeout"

    def failed(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "node", stderr="Injected failure")

    monkeypatch.setattr(subprocess, "run", failed)
    assert native_worker([1], 5, build)["status"] == "error"

    class Response:
        stdout = json.dumps(dict(status="ok", output=[999]))

    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: Response())
    with pytest.raises(ValueError, match="oracle"):
        native_worker([1], 5, build)


def test_native_summary_has_no_invented_memory_or_zero_for_skips():
    rows = [dict(name=n, status="ok", execution_ns=10, reason=None) for n in JS_NAMES]
    rows[-1] = dict(
        name=JS_NAMES[-1], status="skipped", execution_ns=None, reason="domain"
    )
    record = dict(
        config=dict(distribution="uniform", order="random"),
        dataset=dict(n=2),
        javascript_trials=rows,
    )
    data = summary(copy.deepcopy(record), "javascript_trials", JS_NAMES)
    assert all(r["peak_bytes"] is None and r["retained_bytes"] is None for r in data)
    assert data[-1]["execution_ns"] is None and data[-1]["unavailable_trials"] == 1

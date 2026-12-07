import copy

import pytest

from benchmarks.datasets import digest
from benchmarks.harness import environment
from benchmarks.sorting_bench import PROTOCOL, sorting_dataset, worker
from benchmarks.sorting_comparison import (
    NAMES,
    audit,
    collect,
    filename,
    plan,
    summarize,
)


@pytest.fixture(scope="module")
def oracle_record():
    config = next(
        c
        for c in plan()
        if c["n"] == 1000
        and c["distribution"] == "uniform"
        and c["order"] == "ascending"
    )
    values, metadata = sorting_dataset(1000, "uniform", 42, "ascending")
    options = dict(
        alpha=1.0,
        max_depth=32,
        min_partition_size=32,
        max_buckets=65536,
        max_bucket_slots=1000000,
        max_items=100000,
        fallback="timsort",
    )
    rows = []
    for trial in range(3):
        for position, name in enumerate(NAMES):
            row = worker(dict(values=values, name=name, warmup=1, sort_config=options))
            row.update(name=name, trial=trial, position=position)
            rows.append(row)
    return dict(
        schema_version=1,
        operation="sorting",
        protocol=PROTOCOL,
        config=config,
        sort_config=options,
        dataset=metadata,
        expected_output_sha256=digest(sorted(values)),
        environment=environment(),
        trials=rows,
    )


def test_plan_is_complete_and_deterministic():
    configs = plan()
    assert configs == plan()
    assert len(configs) == len({filename(c) for c in configs}) == 24
    assert len(NAMES) == len(set(NAMES)) == 10
    assert {c["n"] for c in configs} == {1000, 10000}
    assert len({c["order"] for c in configs}) == 4


def test_audit_worker_oracle_record(monkeypatch, oracle_record):
    monkeypatch.setattr("benchmarks.sorting_comparison.verify_source", lambda r: None)
    audit(oracle_record)


@pytest.mark.parametrize(
    "damage", ["input", "options", "nan", "missing", "duplicate", "failed"]
)
def test_audit_rejects_corruption(monkeypatch, oracle_record, damage):
    monkeypatch.setattr("benchmarks.sorting_comparison.verify_source", lambda r: None)
    record = copy.deepcopy(oracle_record)
    if damage == "input":
        record["dataset"]["values_sha256"] = "0" * 64
    elif damage == "options":
        record["sort_config"]["max_depth"] = 0
    elif damage == "nan":
        record["trials"][0]["execution_ns"] = float("nan")
    elif damage == "missing":
        record["trials"].pop()
    elif damage == "duplicate":
        record["trials"][0]["name"] = record["trials"][1]["name"]
    else:
        record["trials"][0].update(status="error", execution_ns=None)
    with pytest.raises(ValueError):
        audit(record)


def test_summary_pairs_trials_and_never_converts_skips_to_zero(oracle_record):
    record = copy.deepcopy(oracle_record)
    for row in record["trials"]:
        row["execution_ns"] = 10 if row["name"] == "rnis_hybrid" else 50
        if row["name"] == "insertion_python":
            row.update(status="skipped", execution_ns=None, failure_reason="test guard")
    rows = {r["name"]: r for r in summarize([record])}
    assert rows["heap_python"]["algorithm_time_over_hybrid"] == dict(
        median=5, minimum=5, maximum=5
    )
    assert rows["rnis_hybrid"]["algorithm_time_over_hybrid"]["median"] == 1
    assert rows["insertion_python"]["execution_ns"] is None
    assert rows["insertion_python"]["unavailable_trials"] == 3


def test_incomplete_suite_is_not_silently_summarized(tmp_path):
    with pytest.raises(ValueError, match="Incomplete"):
        collect(tmp_path)

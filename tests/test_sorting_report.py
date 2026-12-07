import copy
import json

import pytest

from benchmarks.datasets import digest
from benchmarks.harness import environment
from benchmarks.sorting_bench import ALGORITHMS, PROTOCOL, sorting_dataset, worker
from benchmarks.sorting_report import collect


@pytest.fixture
def evidence(tmp_path, monkeypatch):
    values, metadata = sorting_dataset(20, "uniform", 42)
    options = dict(alpha=1, max_depth=32)
    record = dict(
        schema_version=1,
        operation="sorting",
        sort_config=options,
        protocol=PROTOCOL,
        config=dict(
            n=20, distribution="uniform", seed=42, order="random", trials=1, warmup=1
        ),
        dataset=metadata,
        environment=environment(),
        expected_output_sha256=digest(sorted(values)),
        trials=[],
    )
    for position, name in enumerate(ALGORITHMS):
        row = worker(dict(values=values, name=name, sort_config=options, warmup=1))
        row.update(
            name=name,
            trial=0,
            position=position,
            track="production" if name == "sorted_builtin" else "educational Python",
        )
        record["trials"].append(row)
    path = tmp_path / "uniform-20.json"
    path.write_text(json.dumps(record))
    # Source provenance is independently checked on real committed archives in CI.
    monkeypatch.setattr("benchmarks.sorting_report.verify_source", lambda r: None)
    return path, record


def test_collect_validated_worker_evidence(evidence):
    path, _ = evidence
    data = collect([path])
    assert len(data["rows"]) == len(ALGORITHMS)
    assert all(row["valid_trials"] == 1 for row in data["rows"])


@pytest.mark.parametrize("damage", ["nan", "output", "missing", "dataset", "failure"])
def test_audit_rejects_corrupted_records(evidence, damage):
    path, original = evidence
    record = copy.deepcopy(original)
    if damage == "nan":
        record["trials"][0]["execution_ns"] = float("nan")
    elif damage == "output":
        record["trials"][0]["output_sha256"] = "0" * 64
    elif damage == "missing":
        record["trials"].pop()
    elif damage == "dataset":
        record["dataset"]["values_sha256"] = "0" * 64
    else:
        record["trials"][0].update(status="error", execution_ns=None)
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        collect([path])

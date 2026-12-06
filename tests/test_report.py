import copy
import json

import pytest

from benchmarks.report import ROOT, verify_measurements


@pytest.fixture
def measurement_record():
    return json.loads(
        (ROOT / "benchmarks/results/native/default/uniform-1000.json").read_text()
    )


def test_archived_measurements_validate(measurement_record):
    verify_measurements(measurement_record)


@pytest.mark.parametrize(
    "field", ["hit_count", "batch_average", "percentile", "allocation", "nonfinite"]
)
def test_inconsistent_evidence_is_rejected(measurement_record, field):
    record = copy.deepcopy(measurement_record)
    lookup = record["trials"][0]["lookups"]["hits"]
    if field == "hit_count":
        lookup["hits"] = 0
    elif field == "batch_average":
        lookup["batch_ns_per_query"] += 100
    elif field == "percentile":
        lookup["latency_ns"]["p99"] += 100
    elif field == "allocation":
        record["allocations"][record["trials"][0]["name"]][0]["retained_bytes"] = -1
    else:
        record["trials"][0]["build_ns"] = float("nan")
    with pytest.raises(ValueError):
        verify_measurements(record)

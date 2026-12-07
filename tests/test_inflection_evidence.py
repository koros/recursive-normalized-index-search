"""Offline provenance and corruption checks on actual captured measurements."""

import copy
import json

import pytest

from benchmarks.inflection_comparison import DIRECTORY, audit


def example():
    return json.loads((DIRECTORY / "uniform-random-1000.json").read_text())


def test_record_is_auditable_without_upstream_checkout_or_node():
    audit(example())


@pytest.mark.parametrize(
    "damage", ["javascript", "pin", "node_memory", "nan", "output", "node_version"]
)
def test_inflection_evidence_rejects_corruption(damage):
    record = copy.deepcopy(example())
    if damage == "javascript":
        record["inflection_build"]["javascript_sha256"] = "0" * 64
    elif damage == "pin":
        record["inflection_build"]["upstream"]["commit"] = "0" * 40
    elif damage == "node_memory":
        record["javascript_trials"][0]["peak_bytes"] = 100
    elif damage == "nan":
        record["javascript_trials"][0]["execution_ns"] = float("nan")
    elif damage == "output":
        record["javascript_trials"][0]["output_sha256"] = "0" * 64
    else:
        record["javascript_trials"][0]["node"] = "invented runtime"
    with pytest.raises(ValueError):
        audit(record)

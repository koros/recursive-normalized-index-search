import json
import subprocess
import sys


def test_isolated_profile_has_real_calls_allocations_and_validated_passes():
    code = """
import json
from benchmarks.rnis_sort_profile import case
row=case(64,"uniform","hybrid")
print(json.dumps(row))
"""
    row = json.loads(
        subprocess.check_output([sys.executable, "-c", code], text=True, timeout=60)
    )
    assert len(row["execution_samples_ns"]) == 3
    assert all(x > 0 for x in row["execution_samples_ns"])
    assert row["peak_bytes"] >= row["retained_bytes"] >= 0
    assert row["profile"]["total_calls"] >= row["profile"]["primitive_calls"] > 0
    assert row["metrics"]["completed"]
    assert {p["phase"] for p in row["phases"]} == {
        "decorated",
        "bucket_headers",
        "scattered",
        "finished",
    }
    assert all(
        p["filtered_bytes"] == sum(s["bytes"] for s in p["sites"])
        for p in row["phases"]
    )

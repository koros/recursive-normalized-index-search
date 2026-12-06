"""The archived cohort is auditable without downloading external headers."""

import copy
import json
from pathlib import Path

import pytest

from benchmarks.learned_audit import verify

ROOT = Path(__file__).resolve().parents[1]
PATHS = sorted((ROOT / "benchmarks/results/learned").glob("*.json"))


@pytest.mark.parametrize("path", PATHS, ids=lambda p: p.stem)
def test_learned_archived_evidence(path):
    record = json.loads(path.read_text())
    # Stored absolute paths describe the recording host, not the audit machine.
    record["config"]["timestamps"] = "/unavailable/original/host/snapshot.geojson"
    verify(record, path.with_suffix(".input"))


@pytest.mark.parametrize("field", ["patch", "settings", "timing", "source", "input"])
def test_learned_audit_rejects_corruption(field, tmp_path):
    path = ROOT / "benchmarks/results/learned/uniform-1000.json"
    record = copy.deepcopy(json.loads(path.read_text()))
    input_path = tmp_path / "changed.input"
    input_path.write_bytes(path.with_suffix(".input").read_bytes())
    if field == "patch":
        record["native_build"]["dependencies"][0]["patch_sha256"] = "0" * 64
    elif field == "settings":
        record["learned_settings"]["alex_expected_insert_frac"] = 1
    elif field == "timing":
        record["trials"][0]["lookups"]["hits"]["latency_ns"]["p99"] = -1
    elif field == "source":
        record["native_build"]["native_source_sha256"] = "0" * 64
    else:
        input_path.write_text(input_path.read_text() + "0\n")
    with pytest.raises(ValueError):
        verify(record, input_path)


def test_learned_figure_manifest_and_table():
    from statistics import median

    from benchmarks.report import sha256

    manifest = json.loads((ROOT / "docs/figures/learned/manifest.json").read_text())
    for entry in manifest["sources"] + manifest["figures"]:
        assert sha256((ROOT / entry["path"]).read_bytes()) == entry["sha256"]
    assert (
        sha256((ROOT / manifest["generator"]).read_bytes())
        == manifest["generator_sha256"]
    )
    record = json.loads(
        (ROOT / "benchmarks/results/learned/uniform-10000.json").read_text()
    )
    prose = (ROOT / "docs/learned-results.md").read_text()
    for name, allocations in record["allocations"].items():
        rows = [r for r in record["trials"] if r["name"] == name]
        expected = (
            f"| {name} | {median(r['build_ns'] / 1000 for r in rows):.2f} | "
            f"{median(r['lookups']['hits']['batch_ns_per_query'] for r in rows):.2f} | "
            f"{median(r['retained_bytes'] for r in allocations):.0f} |"
        )
        assert expected in prose

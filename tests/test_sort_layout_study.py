import copy
import json

import pytest

from benchmarks.rnis_sort_layout import (
    NAMES,
    PROFILE,
    collect,
    filename,
    plan,
    profile_evidence,
    summarize,
)


def test_layout_plan_is_complete_and_seed_balanced():
    cases = plan()
    assert cases == plan()
    assert len(cases) == len({filename(c) for c in cases}) == 18
    assert {c["n"] for c in cases} == {10000, 100000}
    assert {c["seed"] for c in cases} == {7, 19, 43}
    assert all(c["algorithms"] == list(NAMES) for c in cases)


def synthetic(seed, values):
    rows = []
    for trial, value in enumerate(values):
        for name in NAMES:
            flat = "flat" in name
            rows.append(
                dict(
                    name=name,
                    trial=trial,
                    execution_ns=value / 2 if flat else value,
                    peak_bytes=10 if flat else 40,
                    retained_bytes=5,
                )
            )
    return dict(config=dict(seed=seed, n=10000, distribution="uniform"), trials=rows)


def test_aggregation_weights_seeds_not_number_of_repetitions():
    rows = summarize(
        [synthetic(7, [1] * 10), synthetic(19, [10]), synthetic(43, [100])]
    )
    by_name = {r["name"]: r for r in rows}
    assert by_name["rnis_hybrid"]["metrics"]["execution_ns"] == dict(
        median=10, minimum=1, maximum=100
    )
    assert by_name["rnis_flat_hybrid"]["metrics"]["speedup"]["median"] == 2
    assert by_name["rnis_flat_hybrid"]["metrics"]["peak_memory_ratio"]["median"] == 4
    with pytest.raises(ValueError, match="Missing/duplicate"):
        summarize([synthetic(7, [1]), synthetic(7, [2]), synthetic(43, [3])])


def test_committed_profiles_remain_auditable_and_baseline_is_unchanged():
    assert len(profile_evidence()["cases"]) == 6


def test_incomplete_layout_suite_rejected(tmp_path):
    with pytest.raises(ValueError, match="Incomplete"):
        collect(tmp_path)


def test_corrupt_phase_allocation_totals_rejected(monkeypatch, tmp_path):
    import benchmarks.rnis_sort_layout as module

    record = copy.deepcopy(json.loads(PROFILE.read_text()))
    record["cases"][0]["phases"][0]["filtered_bytes"] += 1
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(record))
    monkeypatch.setattr(module, "PROFILE", path)
    with pytest.raises(ValueError, match="allocation totals"):
        profile_evidence()


@pytest.mark.parametrize("corruption", ["routing", "nonfinite", "checksum", "memory"])
def test_record_audit_rejects_corrupt_evidence(corruption):
    from benchmarks.rnis_sort_layout import DIRECTORY, audit

    record = json.loads((DIRECTORY / "uniform-10000-seed7.json").read_text())
    row = next(r for r in record["trials"] if r["name"] == "rnis_flat_hybrid")
    if corruption == "routing":
        row["metrics"]["index_calculations"] += 1
    elif corruption == "nonfinite":
        row["execution_ns"] = float("nan")
    elif corruption == "checksum":
        row["output_sha256"] = "0" * 64
    else:
        row["retained_bytes"] = row["peak_bytes"] + 1
    with pytest.raises(ValueError):
        audit(record)

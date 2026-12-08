import copy
import json

import pytest

from benchmarks.native_sort import (
    DIRECTORY,
    NAMES,
    audit,
    collect,
    encode,
    filename,
    plan,
)


def test_native_sort_protocol_boundaries():
    assert len(plan()) == len({filename(c) for c in plan()}) == 18
    assert len(NAMES) == 6
    assert encode([-(2**63), 2**63 - 1]).endswith(
        "-9223372036854775808 9223372036854775807\n"
    )
    for invalid in ([2**63], [-(2**63) - 1], [True], [1.0]):
        with pytest.raises(ValueError, match="int64"):
            encode(invalid)


def test_incomplete_native_study_rejected(tmp_path):
    with pytest.raises(ValueError, match="incomplete"):
        collect(tmp_path)


@pytest.mark.parametrize(
    "corruption",
    [
        "source",
        "checksum",
        "nan",
        "allocation",
        "instrumented_time",
        "guard",
        "missing_trial",
    ],
)
def test_native_study_evidence_corruption_rejected(corruption):
    record = copy.deepcopy(
        json.loads((DIRECTORY / "uniform-10000-seed7.json").read_text())
    )
    if corruption == "source":
        record["sources"]["native/include/rnis_sort.hpp"] = "0" * 64
    elif corruption == "checksum":
        record["input_sha256"] = "0" * 64
    elif corruption == "nan":
        record["trials"][0]["timing"]["execution_ns"] = float("nan")
    elif corruption == "allocation":
        record["trials"][0]["memory"]["retained_bytes"] += 1
    elif corruption == "instrumented_time":
        record["native_build"]["binaries"]["sort_bench"]["flags"].append(
            "-DRNIS_TRACK_ALLOCATIONS"
        )
    elif corruption == "guard":
        record["trials"][0]["timing"] = dict(status="guard", reason="max_depth")
    else:
        record["trials"].pop()
    with pytest.raises(ValueError):
        audit(record)


def test_committed_native_sort_study_is_reproducible():
    result = collect(DIRECTORY)
    assert result["trials"] == 540
    assert len(result["rows"]) == 36


def test_cache_profiles_and_manifest_reproduce():
    from benchmarks.native_sort_cache import DIRECTORY as CACHE
    from benchmarks.native_sort_cache import collect as cache_collect

    assert len(cache_collect(CACHE)["profiles"]) == 4

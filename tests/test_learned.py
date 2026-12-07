"""Optional pinned-native checks; fetch explicitly, never during pytest."""

import os
import subprocess
from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from benchmarks.learned import (
    ALGORITHMS,
    MAX_KEY,
    MIN_KEY,
    encode_input,
    fixed_width_dataset,
    fixed_width_workloads,
    run,
)
from benchmarks.learned_build import BUILD, build_targets


@pytest.fixture(scope="module")
def learned():
    if not all((BUILD / f"{name}-upstream").exists() for name in ("alex", "pgm")):
        if os.environ.get("RNIS_REQUIRE_LEARNED") == "1":
            pytest.fail("Fetch pinned sources before mandatory learned checks")
        pytest.skip("Optional learned dependencies have not been fetched")
    return build_targets()


def test_learned_cpp_oracle(learned):
    subprocess.run(
        [learned["binaries"]["learned_tests"]["path"]], check=True, timeout=60
    )


@settings(max_examples=60, deadline=None)
@given(
    values=st.lists(st.integers(MIN_KEY, MAX_KEY), max_size=100),
    probes=st.lists(st.integers(MIN_KEY, MAX_KEY), max_size=20),
    shift=st.sampled_from([0, 1700000000000]),
)
def test_learned_count_oracle(learned, values, probes, shift):
    # Add a tight duplicate-heavy timestamp/zero cluster to the broad domain.
    values += [shift, shift, shift + 1, shift + 3]
    queries = [MIN_KEY, MAX_KEY, shift + 2, *values, *probes]
    payload = (
        f"{len(values)} {len(queries)}\n" + " ".join(map(str, values + queries)) + "\n"
    )
    output = subprocess.check_output(
        [learned["binaries"]["learned_probe"]["path"]],
        input=payload,
        text=True,
        timeout=30,
    )
    reference = Counter(values)
    assert [list(map(int, row.split())) for row in output.splitlines()] == [
        [reference[key]] * len(ALGORITHMS) for key in queries
    ]


@pytest.mark.parametrize("values,queries", [([MAX_KEY + 1], [0]), ([0], [MIN_KEY - 1])])
def test_learned_rejects_domain(learned, values, queries):
    payload = (
        f"{len(values)} {len(queries)}\n" + " ".join(map(str, values + queries)) + "\n"
    )
    result = subprocess.run(
        [learned["binaries"]["learned_probe"]["path"]],
        input=payload,
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 1
    assert "domain" in result.stderr
    with pytest.raises(ValueError):
        encode_input(
            values, dict(hits=queries, out_of_range_misses=[], in_range_misses=[])
        )


def test_learned_benchmark_protocol(learned):
    result, payload = run(
        dict(
            n=30,
            queries=4,
            trials=1,
            warmup=1,
            seed=42,
            distribution="outlier52",
            timestamps="unused",
            alpha=1,
            max_depth=32,
            max_buckets=65536,
        )
    )
    assert payload and len(result["trials"]) == len(ALGORITHMS)
    assert result["learned_settings"]["alex_expected_insert_frac"] == 0
    for rows in result["allocations"].values():
        assert len(rows) == 1
        assert rows[0]["peak_bytes"] >= rows[0]["retained_bytes"] > 0


@pytest.mark.parametrize("distribution", ["uniform", "clustered", "outlier52"])
@pytest.mark.parametrize("seed", [7, 19, 43])
def test_large_learned_count_oracle(learned, distribution, seed):
    values, _ = fixed_width_dataset(100000, distribution, seed)
    workloads = fixed_width_workloads(values, 300, seed + 1)
    queries = [MIN_KEY, MAX_KEY, *[q for keys in workloads.values() for q in keys]]
    payload = (
        f"{len(values)} {len(queries)}\n" + " ".join(map(str, values + queries)) + "\n"
    )
    output = subprocess.check_output(
        [learned["binaries"]["learned_probe"]["path"]],
        input=payload,
        text=True,
        timeout=60,
    )
    reference = Counter(values)
    assert [list(map(int, row.split())) for row in output.splitlines()] == [
        [reference[key]] * len(ALGORITHMS) for key in queries
    ]

import os
import subprocess

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from benchmarks.native_build import build_targets
from rnis.sorting import SortConfig, SortLimitError, SortMetrics
from rnis.sorting_flat import rnis_sort_flat

NAMES = (
    "rnis_baseline",
    "rnis_hybrid",
    "merge",
    "radix",
    "std_stable_sort",
    "std_sort",
)


@pytest.fixture(scope="module")
def binaries():
    return build_targets(
        ("sort_bench", "sort_memory"), os.environ.get("RNIS_NATIVE_SORT_SANITIZE")
    )["binaries"]


def payload(values, config):
    return (
        f"{len(values)} {config.alpha} {config.max_depth} {config.min_partition_size} "
        f"{config.max_buckets} {config.max_bucket_slots} {config.max_items}\n"
        + " ".join(map(str, values))
        + "\n"
    )


@settings(max_examples=65, deadline=None)
@given(
    values=st.lists(st.integers(-(2**63), 2**63 - 1), max_size=100),
    alpha=st.sampled_from([0.25, 1.0, 2.0]),
    depth=st.sampled_from([0, 1, 4, 32]),
    buckets=st.sampled_from([2, 16, 65536]),
    slots=st.sampled_from([0, 12, 1000000]),
)
def test_native_stability_routing_and_guard_parity(
    binaries, values, alpha, depth, buckets, slots
):
    for mode in ("baseline", "hybrid"):
        config = SortConfig(
            variant=mode,
            alpha=alpha,
            max_depth=depth,
            max_buckets=buckets,
            max_bucket_slots=slots,
        )
        result = subprocess.run(
            [binaries["sort_bench"]["path"], "rnis_" + mode, "probe"],
            input=payload(values, config),
            text=True,
            capture_output=True,
        )
        metrics = SortMetrics()
        try:
            expected = rnis_sort_flat(
                list(enumerate(values)),
                key=lambda r: r[1],
                config=config,
                metrics=metrics,
            )
        except SortLimitError:
            assert (
                result.returncode == 3 and result.stderr.strip() == metrics.limit_reason
            )
            continue
        assert result.returncode == 0, result.stderr
        lines = result.stdout.splitlines()
        assert list(map(int, lines[0].split())) == [
            metrics.partition_count,
            metrics.allocated_bucket_slots,
            metrics.index_calculations,
            metrics.fallback_items,
            metrics.max_depth,
        ]
        assert [tuple(map(int, line.split())) for line in lines[1:]] == [
            (key, identity) for identity, key in expected
        ]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize(
    "values",
    [
        [],
        [0],
        [2] * 100,
        [-(2**63), 2**63 - 1, -1, 0, 1] * 10,
        list(range(200, -1, -1)),
    ],
)
def test_native_references_and_memory(binaries, name, values):
    for binary in binaries.values():
        result = subprocess.run(
            [binary["path"], name, "measure"],
            input=payload(values, SortConfig()),
            text=True,
            capture_output=True,
        )
        assert result.returncode == 0, result.stderr
        elapsed, peak, retained = map(int, result.stdout.split())
        assert elapsed >= 0 and peak >= retained >= 0


@pytest.mark.parametrize(
    "header",
    [
        "1 nan 32 32 64 100 100\n1\n",
        "1 -1 32 32 64 100 100\n1\n",
        "1 1 -1 32 64 100 100\n1\n",
        "1 1 32 32 64 -1 100\n1\n",
        "1 1 32 32 1 100 100\n1\n",
        "1 1 32 32 64 100 100\n9223372036854775808\n",
    ],
)
def test_native_invalid_input(binaries, header):
    result = subprocess.run(
        [binaries["sort_bench"]["path"], "rnis_hybrid", "probe"],
        input=header,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 2


def test_native_input_limit(binaries):
    result = subprocess.run(
        [binaries["sort_bench"]["path"], "rnis_hybrid", "probe"],
        input=payload([1, 2], SortConfig(max_items=1)),
        text=True,
        capture_output=True,
    )
    assert result.returncode == 3 and result.stderr.strip() == "max_items"

from bisect import bisect_left, bisect_right
from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from rnis import RNIS
from rnis.ordered import OrderedAdaptiveRNIS, OrderedRNIS

VARIANTS = ["baseline", "linear", "log", "sqrt", "piecewise", "adaptive"]


def build(values, variant, **kwargs):
    if variant == "baseline":
        return OrderedRNIS(values, **kwargs)
    return OrderedAdaptiveRNIS(values, policy=variant, **kwargs)


@pytest.mark.parametrize("variant", VARIANTS)
@settings(max_examples=80, deadline=None)
@given(
    values=st.lists(st.integers(), max_size=70),
    key=st.integers(),
    lo=st.one_of(st.none(), st.integers()),
    hi=st.one_of(st.none(), st.integers()),
    depth=st.sampled_from([0, 1, 4, 32]),
    buckets=st.sampled_from([2, 8, 64]),
)
def test_ordered_oracles(variant, values, key, lo, hi, depth, buckets):
    index = build(values, variant, max_depth=depth, max_buckets=buckets)
    counts = Counter(values)
    keys = sorted(counts)
    assert list(index.items(lo, hi)) == [
        (k, counts[k])
        for k in keys
        if (lo is None or k >= lo) and (hi is None or k <= hi)
    ]
    for inclusive in [False, True]:
        before = (bisect_right if inclusive else bisect_left)(keys, key) - 1
        after = (bisect_left if inclusive else bisect_right)(keys, key)
        assert index.predecessor(key, inclusive=inclusive) == (
            (keys[before], counts[keys[before]]) if before >= 0 else None
        )
        assert index.successor(key, inclusive=inclusive) == (
            (keys[after], counts[keys[after]]) if after < len(keys) else None
        )
    assert index.count(key) == counts[key]
    assert index.range_diagnostics(lo, hi)["yielded_items"] == len(
        list(index.items(lo, hi))
    )


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("depth", [0, 1, 32])
def test_extremes_and_duplicate_counts(variant, depth):
    huge = 10**1000
    values = [-huge] * 100 + [0, 0, 2, 2, huge]
    index = build(values, variant, max_depth=depth, max_buckets=2)
    assert list(index.items(-huge, huge)) == sorted(Counter(values).items())
    assert index.predecessor(-huge) is None
    assert index.predecessor(-huge, inclusive=True) == (-huge, 100)
    assert index.successor(huge) is None
    assert index.successor(huge, inclusive=True) == (huge, 1)
    assert index.predecessor(1) == (0, 2)
    assert index.successor(1) == (2, 2)
    assert list(index.items(huge, -huge)) == []


@pytest.mark.parametrize("values", [[], [5], [0, 2, 100]])
@pytest.mark.parametrize("invalid", [True, 1.0, "1", None])
def test_query_validation(values, invalid):
    index = OrderedRNIS(values)
    for query in [index.predecessor, index.successor]:
        with pytest.raises(TypeError):
            query(invalid)
        with pytest.raises(TypeError):
            query(1, inclusive=1)
    if invalid is not None:
        with pytest.raises(TypeError):
            list(index.items(invalid))
        with pytest.raises(TypeError):
            index.range_diagnostics(hi=invalid)


def test_sparse_range_pruning_and_neighbors():
    index = OrderedRNIS([0, 10, 10, 65535], alpha=100000, max_buckets=65536)
    assert index.stats()["slots"] == 65536
    assert list(index.items(10, 10)) == [(10, 2)]
    metrics = index.range_diagnostics(10, 10)
    assert metrics["examined_children"] == 1
    assert metrics["visited_nodes"] == 2
    assert index.range_diagnostics(11, 65534)["examined_children"] == 0
    assert index.predecessor(11) == (10, 2)
    assert index.successor(11) == (65535, 1)
    assert index.predecessor(10) == (0, 1)
    assert index.successor(10) == (65535, 1)


def test_fallback_ranges_and_diagnostics():
    # A large fallback should only yield the requested interval.
    index = OrderedRNIS(range(10000), max_depth=0)
    assert list(index.items(5000, 5002)) == [(5000, 1), (5001, 1), (5002, 1)]
    assert index.range_diagnostics(5000, 5002) == dict(
        visited_nodes=1, examined_children=0, yielded_items=3, fallback_bisects=2
    )


def test_baseline_structure_and_membership_preserved():
    values = [1, 1, 2, 10, 100, 10**100]
    baseline = RNIS(values, max_buckets=4)
    ordered = OrderedRNIS(values, max_buckets=4)
    assert ordered.root == baseline.root
    for key in values + [-1, 3, 10**100 + 1]:
        assert ordered.search(key) == baseline.search(key)
    for field, value in baseline.stats().items():
        assert ordered.stats()[field] == value
    assert not hasattr(baseline, "predecessor")
    assert not hasattr(baseline, "successor")


def test_empty_singleton_and_open_ranges():
    for values in [[], [5], [1, 5, 10]]:
        index = OrderedRNIS(values)
        assert list(index.items()) == sorted(Counter(values).items())
        assert list(index.items(lo=6)) == [(k, c) for k, c in index.items() if k >= 6]
        assert list(index.items(hi=6)) == [(k, c) for k, c in index.items() if k <= 6]
        assert index.range_diagnostics(10, 1)["yielded_items"] == 0
    assert OrderedRNIS([]).predecessor(0) is None
    assert OrderedRNIS([]).successor(0) is None
    assert OrderedRNIS([5]).predecessor(6) == (5, 1)
    assert OrderedRNIS([5]).successor(4) == (5, 1)

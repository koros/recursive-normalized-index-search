from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from rnis import RNIS


@settings(max_examples=150, deadline=None)
@given(
    values=st.lists(st.integers(), max_size=100),
    queries=st.lists(st.integers(), max_size=20),
    alpha=st.sampled_from([0.01, 0.25, 1, 2, 100]),
    depth=st.sampled_from([0, 1, 4, 32]),
    buckets=st.sampled_from([2, 3, 16, 128]),
    lo=st.one_of(st.none(), st.integers()),
    hi=st.one_of(st.none(), st.integers()),
)
def test_counter_oracle(values, queries, alpha, depth, buckets, lo, hi):
    expected = Counter(values)
    index = RNIS(values, alpha, depth, buckets)
    assert list(index.items()) == sorted(expected.items())
    assert list(index.items(lo, hi)) == [
        (k, c)
        for k, c in sorted(expected.items())
        if (lo is None or k >= lo) and (hi is None or k <= hi)
    ]
    for key in values + queries:
        count, steps = index.search(key)
        assert count == expected[key]
        assert 0 <= steps <= depth
    assert index.stats()["depth"] <= depth


@pytest.mark.parametrize("depth", [0, 1, 32, 128])
def test_huge_integers_and_duplicates(depth):
    huge = 10**1000
    values = [-huge] * 1000 + [0] * 2000 + [1, huge - 1, huge]
    index = RNIS(values, max_depth=depth, max_buckets=2)
    assert list(index.items()) == sorted(Counter(values).items())
    for key in [-huge - 1, -huge, -1, 0, 1, huge - 1, huge, huge + 1]:
        assert index.count(key) == Counter(values)[key]
    assert list(index.items(1, 0)) == []


@pytest.mark.parametrize(
    "config",
    [
        {"alpha": 0},
        {"alpha": -1},
        {"alpha": float("nan")},
        {"alpha": float("inf")},
        {"alpha": True},
        {"alpha": "1"},
        {"alpha": 10**1000},
        {"max_depth": -1},
        {"max_depth": 129},
        {"max_depth": 1.5},
        {"max_depth": True},
        {"max_depth": None},
        {"max_buckets": 1},
        {"max_buckets": 2.5},
        {"max_buckets": True},
        {"max_buckets": float("inf")},
    ],
)
def test_invalid_configuration(config):
    with pytest.raises(ValueError, match="Invalid configuration"):
        RNIS([], **config)


@pytest.mark.parametrize("key", [True, 1.0, "1", None])
def test_invalid_keys_and_bounds(key):
    with pytest.raises(TypeError):
        RNIS([key])
    for values in [[], [1], [1, 2]]:
        index = RNIS(values)
        with pytest.raises(TypeError):
            index.search(key)
        if key is None:
            continue
        with pytest.raises(TypeError):
            list(index.items(key))
        with pytest.raises(TypeError):
            list(index.items(hi=key))


def test_fallback_and_stats():
    index = RNIS([3, 1, 3, 2], max_depth=0)
    assert index.search(3) == (2, 0)
    assert index.search(4) == (0, 0)
    assert index.stats() == dict(
        nodes=0, slots=0, empty=0, leaves=0, fallbacks=1, depth=0
    )
    assert list(index.items(2, 3)) == [(2, 1), (3, 2)]
    assert list(RNIS([]).items()) == []
    assert RNIS([]).count(0) == 0
    assert RNIS([1]).count(0) == 0


@given(st.integers(min_value=1, max_value=10000))
def test_mapping_is_monotone(buckets):
    lo, hi = -(10**1000), 10**1000
    keys = [lo, -1, 0, 1, hi]
    mapped = [RNIS.index(key, lo, hi, buckets) for key in keys]
    assert mapped == sorted(mapped)
    assert mapped[0] == 0
    assert mapped[-1] == buckets - 1

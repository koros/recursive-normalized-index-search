from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from rnis import RNIS
from rnis.experimental import AdaptiveRNIS, Mapping, ModelNode

POLICIES = ["linear", "log", "sqrt", "piecewise", "adaptive"]


@pytest.mark.parametrize("policy", POLICIES)
@settings(max_examples=80, deadline=None)
@given(
    values=st.lists(st.integers(), max_size=60),
    query=st.integers(),
    bounds=st.tuples(st.integers(), st.integers()),
    depth=st.sampled_from([0, 1, 4, 32]),
    buckets=st.sampled_from([2, 3, 32]),
)
def test_adaptive_counter_oracle(policy, values, query, bounds, depth, buckets):
    index = AdaptiveRNIS(values, policy=policy, max_depth=depth, max_buckets=buckets)
    expected = Counter(values)
    assert list(index.items()) == sorted(expected.items())
    lo, hi = bounds
    assert list(index.items(lo, hi)) == [
        (k, c) for k, c in sorted(expected.items()) if lo <= k <= hi
    ]
    for key in values + [query]:
        assert index.count(key) == expected[key]
        assert index.search(key)[1] <= depth
    stats = index.stats()
    assert stats["depth"] <= depth
    assert sum(stats["models"].values()) == stats["nodes"]
    assert sum(stats["bucket_occupancy_histogram"].values()) == stats["slots"]


@pytest.mark.parametrize("kind", POLICIES[:-1])
@settings(deadline=None)
@given(
    keys=st.lists(st.integers(), min_size=2, max_size=60, unique=True),
    queries=st.lists(st.integers(), max_size=30),
    b=st.integers(2, 100),
)
def test_mapping_monotonicity(kind, keys, queries, b):
    ordered = sorted(keys)
    model = Mapping.fit(kind, ordered, b, segments=8)
    probes = sorted(set(keys + queries))
    mapped = [model.bucket(key) for key in probes]
    assert mapped == sorted(mapped)
    assert all(0 <= slot < b for slot in mapped)
    assert model.bucket(ordered[0]) == 0
    assert model.bucket(ordered[-1]) == b - 1


@pytest.mark.parametrize("policy", POLICIES)
def test_huge_keys_duplicates_and_depth_fallback(policy):
    huge = 10**1000
    values = [-huge] * 100 + list(range(20)) + [huge]
    index = AdaptiveRNIS(values, policy=policy, max_depth=1, max_buckets=2)
    assert list(index.items()) == sorted(Counter(values).items())
    assert index.stats()["fallbacks"] > 0
    for key in [-huge - 1, -huge, -1, 0, 19, 20, huge - 1, huge, huge + 1]:
        assert index.count(key) == Counter(values)[key]


def test_linear_baseline_parity():
    values = [0, 1, 1, 5, 10, 10**100]
    baseline = RNIS(values, max_buckets=4)
    variant = AdaptiveRNIS(values, policy="linear", max_buckets=4)
    for key in values + [-1, 2, 10**100 + 1]:
        assert variant.search(key) == baseline.search(key)
    for key, value in baseline.stats().items():
        assert variant.stats()[key] == value


def test_adaptive_selection_and_profile():
    values = list(range(50)) + [10**100]
    index = AdaptiveRNIS(values, policy="adaptive", profile=True)
    assert isinstance(index.root, ModelNode)
    candidates = [Mapping.fit(kind, sorted(values), 51, 8) for kind in POLICIES[:-1]]

    def score(model):
        return sum(c * c for c in Counter(model.bucket(k) for k in values).values())

    assert score(index.root.model) == min(map(score, candidates))
    assert index.stats()["model_selection_ns"] > 0
    assert index.stats()["build_model_evaluations"] >= 4 * len(values)
    assert AdaptiveRNIS(values).stats()["model_selection_ns"] is None


@pytest.mark.parametrize(
    "kwargs",
    [dict(policy="unknown"), dict(segments=0), dict(segments=True), dict(segments=129)],
)
def test_invalid_experimental_config(kwargs):
    with pytest.raises(ValueError):
        AdaptiveRNIS([], **kwargs)


@pytest.mark.parametrize("key", [True, 1.0, None, "1"])
def test_experimental_key_validation(key):
    with pytest.raises(TypeError):
        AdaptiveRNIS([key])
    index = AdaptiveRNIS([1, 2])
    with pytest.raises(TypeError):
        index.search(key)
    if key is not None:
        with pytest.raises(TypeError):
            list(index.items(key))


def test_unknown_internal_mapping():
    with pytest.raises(ValueError):
        Mapping.fit("unknown", [0, 1], 2)


def test_log_octave_boundaries_and_piecewise_anchors():
    from rnis.experimental import log_coordinate

    probes = sorted({0, 1, 2, *(2**i + d for i in range(1, 100) for d in [-1, 0, 1])})
    coordinates = [log_coordinate(key) for key in probes]
    assert coordinates == sorted(coordinates)
    keys = [-1000, -100, 0, 1, 2, 100, 10000]
    for segments in [1, 2, 8, 128]:
        model = Mapping.fit("piecewise", keys, 16, segments)
        probes = sorted({*(a + d for a in model.anchors for d in [-1, 0, 1]), *keys})
        mapped = [model.bucket(key) for key in probes]
        assert mapped == sorted(mapped)

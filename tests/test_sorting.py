from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from rnis.sorting import SortConfig, SortLimitError, SortMetrics, rnis_sort


@pytest.mark.parametrize("variant", ["baseline", "hybrid"])
@settings(max_examples=100, deadline=None)
@given(
    values=st.lists(st.integers(), max_size=100),
    alpha=st.sampled_from([0.125, 1, 4]),
    fallback=st.sampled_from(["timsort", "insertion"]),
)
def test_sort_matches_oracle_without_mutation(variant, values, alpha, fallback):
    original = values.copy()
    metrics = SortMetrics()
    config = SortConfig(
        variant=variant, alpha=alpha, max_depth=128, max_buckets=128, fallback=fallback
    )
    result = rnis_sort(values, config=config, metrics=metrics)
    assert result == sorted(original)
    assert Counter(result) == Counter(original)
    assert values == original
    assert metrics.completed
    assert metrics.input_items == len(values)
    assert (
        metrics.allocated_bucket_slots
        == metrics.empty_buckets + metrics.occupied_buckets
    )
    assert metrics.index_calculations >= metrics.collision_items
    assert metrics.max_depth <= config.max_depth
    if variant == "baseline":
        assert metrics.fallback_partitions == 0


@pytest.mark.parametrize("variant", ["baseline", "hybrid"])
@pytest.mark.parametrize("fallback", ["timsort", "insertion"])
@settings(max_examples=50, deadline=None)
@given(keys=st.lists(st.integers(-100, 100), max_size=70))
def test_stable_records_key_once(variant, fallback, keys):
    records = [dict(key=key, ordinal=i) for i, key in enumerate(keys)]
    calls = []

    def key(record):
        calls.append(record["ordinal"])
        return record["key"]

    metrics = SortMetrics()
    config = SortConfig(variant=variant, max_depth=128, fallback=fallback)
    result = rnis_sort(iter(records), key=key, config=config, metrics=metrics)
    expected = sorted(records, key=lambda r: r["key"])
    assert all(a is b for a, b in zip(result, expected))
    assert len(result) == len(expected)
    assert calls == list(range(len(keys)))
    assert metrics.key_evaluations == len(keys)


@pytest.mark.parametrize(
    "reason,config",
    [
        ("max_depth", dict(max_depth=0)),
        ("bucket_budget", dict(max_bucket_slots=0, min_partition_size=0)),
    ],
)
def test_baseline_guard_is_explicit_and_hybrid_falls_back(reason, config):
    values = [4, -(10**1000), 3, 4, 10**1000]
    metrics = SortMetrics()
    with pytest.raises(SortLimitError, match=reason):
        rnis_sort(
            values, config=SortConfig(variant="baseline", **config), metrics=metrics
        )
    assert not metrics.completed and metrics.limit_reason == reason
    for method in ("timsort", "insertion"):
        assert rnis_sort(
            values, config=SortConfig(fallback=method, **config), metrics=metrics
        ) == sorted(values)
        assert metrics.fallback_reasons == {reason: 1}
        assert metrics.completed and metrics.limit_reason is None


def test_pathological_depth_iterative_baseline_and_bounded_hybrid():
    values = [1000**i for i in range(100)]
    assert (
        rnis_sort(
            values[::-1],
            config=SortConfig(variant="baseline", max_depth=200, max_buckets=2),
        )
        == values
    )
    metrics = SortMetrics()
    assert (
        rnis_sort(
            values[::-1],
            config=SortConfig(max_depth=3, min_partition_size=0),
            metrics=metrics,
        )
        == values
    )
    assert metrics.max_depth == 3 and metrics.fallback_reasons["max_depth"]
    with pytest.raises(SortLimitError):
        rnis_sort(values, config=SortConfig(variant="baseline", max_depth=3))


@pytest.mark.parametrize("values", [[], [1], [2] * 100])
def test_trivial_partitions_need_no_bucket_or_depth_budget(values):
    metrics = SortMetrics()
    assert (
        rnis_sort(
            values,
            config=SortConfig(variant="baseline", max_depth=0, max_bucket_slots=0),
            metrics=metrics,
        )
        == values
    )
    assert metrics.allocated_bucket_slots == 0


def test_total_bucket_budget_is_cumulative():
    metrics = SortMetrics()
    values = [0, 1, 2, 1000, 1001, 1002]
    result = rnis_sort(
        values[::-1],
        config=SortConfig(min_partition_size=0, max_buckets=2, max_bucket_slots=2),
        metrics=metrics,
    )
    assert result == values
    assert metrics.allocated_bucket_slots == 2
    assert metrics.fallback_reasons == {"bucket_budget": 2}


@pytest.mark.parametrize(
    "values,key",
    [
        ([True], None),
        ([1.2], None),
        ([None], None),
        (["1"], None),
        ([1], lambda _: True),
    ],
)
def test_invalid_integer_keys(values, key):
    with pytest.raises(TypeError):
        rnis_sort(values, key=key)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(alpha=True),
        dict(alpha=0),
        dict(alpha=float("nan")),
        dict(alpha=float("inf")),
        dict(alpha=10**1000),
        dict(variant="flat"),
        dict(fallback="quicksort"),
        dict(max_depth=True),
        dict(max_depth=-1),
        dict(min_partition_size=-1),
        dict(max_buckets=1),
        dict(max_bucket_slots=-1),
        dict(max_items=-1),
    ],
)
def test_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        SortConfig(**kwargs)


def test_api_validation_and_input_guard():
    for kwargs in [dict(config={}), dict(key=3), dict(metrics={})]:
        with pytest.raises(TypeError):
            rnis_sort([1], **kwargs)
    metrics = SortMetrics(completed=True, fallback_reasons={"stale": 1})
    values = [3, 2, 1]
    with pytest.raises(SortLimitError, match="max_items"):
        rnis_sort(iter(values), config=SortConfig(max_items=2), metrics=metrics)
    assert values == [3, 2, 1]
    assert metrics.input_items == 2 and not metrics.completed
    assert metrics.limit_reason == "max_items" and metrics.fallback_reasons == {}
    assert rnis_sort([], config=SortConfig(max_items=0)) == []

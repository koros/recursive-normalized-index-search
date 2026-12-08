from dataclasses import asdict

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from rnis.sorting import SortConfig, SortLimitError, SortMetrics, rnis_sort
from rnis.sorting_flat import rnis_sort_flat


@pytest.mark.parametrize("variant", ["baseline", "hybrid"])
@settings(max_examples=100, deadline=None)
@given(
    values=st.lists(st.integers(), max_size=100),
    alpha=st.sampled_from([0.125, 1.0, 4.0]),
    depth=st.sampled_from([0, 1, 4, 128]),
    budget=st.sampled_from([0, 2, 64, 100000]),
    threshold=st.sampled_from([0, 4, 32]),
    fallback=st.sampled_from(["timsort", "insertion"]),
)
def test_flat_matches_baseline_semantics_and_complete_diagnostics(
    variant, values, alpha, depth, budget, threshold, fallback
):
    config = SortConfig(
        variant=variant,
        alpha=alpha,
        max_depth=depth,
        max_bucket_slots=budget,
        max_buckets=64,
        min_partition_size=threshold,
        fallback=fallback,
    )
    before = list(values)
    base_metrics = SortMetrics()
    flat_metrics = SortMetrics()
    try:
        expected = rnis_sort(values, config=config, metrics=base_metrics)
    except SortLimitError:
        with pytest.raises(SortLimitError):
            rnis_sort_flat(values, config=config, metrics=flat_metrics)
        assert flat_metrics.limit_reason == base_metrics.limit_reason
    else:
        assert (
            rnis_sort_flat(values, config=config, metrics=flat_metrics)
            == expected
            == sorted(values)
        )
        baseline, flat = asdict(base_metrics), asdict(flat_metrics)
        assert flat.pop("index_calculations") == 2 * baseline.pop("index_calculations")
        assert flat == baseline
    assert values == before


@pytest.mark.parametrize("fallback", ["timsort", "insertion"])
@settings(max_examples=80, deadline=None)
@given(
    keys=st.lists(st.integers(-100, 100), max_size=90),
    depth=st.sampled_from([0, 1, 32]),
    threshold=st.sampled_from([0, 32]),
)
def test_stable_records_cached_keys_once(fallback, keys, depth, threshold):
    records = [dict(key=k, ordinal=i) for i, k in enumerate(keys)]
    calls = []

    def key(row):
        calls.append(row["ordinal"])
        return row["key"]

    result = rnis_sort_flat(
        iter(records),
        key=key,
        config=SortConfig(
            max_depth=depth, min_partition_size=threshold, fallback=fallback
        ),
    )
    expected = sorted(records, key=lambda r: r["key"])
    assert len(result) == len(expected) and all(
        a is b for a, b in zip(result, expected)
    )
    assert calls == list(range(len(keys)))
    assert [r["ordinal"] for r in records] == list(range(len(keys)))


@pytest.mark.parametrize("keyed", [False, True])
@pytest.mark.parametrize("fallback", ["timsort", "insertion"])
def test_extremes_duplicate_identity_and_deep_fallback(keyed, fallback):
    values = [-(10**1000), 4, 4, 0, 10**1000, -1] * 5
    records = [(k, i) for i, k in enumerate(values)] if keyed else values
    key = (lambda p: p[0]) if keyed else None
    for depth in (0, 1, 32):
        result = rnis_sort_flat(
            records,
            key=key,
            config=SortConfig(
                max_depth=depth, min_partition_size=0, fallback=fallback, max_buckets=2
            ),
        )
        assert result == sorted(records, key=key)
    geometric = [1000**i for i in range(100)]
    assert (
        rnis_sort_flat(
            geometric[::-1],
            config=SortConfig(variant="baseline", max_depth=128, max_buckets=2),
        )
        == geometric
    )


@pytest.mark.parametrize("values", [[], [3], [9] * 100])
def test_uniform_needs_no_bucket_budget(values):
    stats = SortMetrics()
    assert (
        rnis_sort_flat(
            values,
            config=SortConfig(variant="baseline", max_depth=0, max_bucket_slots=0),
            metrics=stats,
        )
        == values
    )
    assert stats.allocated_bucket_slots == 0 and stats.fallback_partitions == 0


@pytest.mark.parametrize(
    "values,key", [([True], None), ([1.5], None), ([None], None), ([1], lambda x: True)]
)
def test_invalid_keys(values, key):
    with pytest.raises(TypeError):
        rnis_sort_flat(values, key=key)


def test_api_input_limits_and_metrics_reset():
    for kwargs in [dict(config={}), dict(key=3), dict(metrics={})]:
        with pytest.raises(TypeError):
            rnis_sort_flat([1], **kwargs)
    stats = SortMetrics(completed=True, fallback_reasons={"stale": 1})
    with pytest.raises(SortLimitError):
        rnis_sort_flat(iter([3, 2, 1]), config=SortConfig(max_items=2), metrics=stats)
    assert (
        stats.limit_reason == "max_items"
        and not stats.completed
        and stats.input_items == 2
    )
    assert stats.fallback_reasons == {}
    with pytest.raises(SortLimitError):
        rnis_sort_flat([3], config=SortConfig(max_items=0))
    assert rnis_sort_flat([None, None], key=lambda x: 0) == [None, None]


def test_keyed_pure_layout_preserves_identity():
    records = [
        dict(key=k, i=i) for i, k in enumerate([4, 1, 4, -(10**100), 1, 10**100])
    ]
    result = rnis_sort_flat(
        records,
        key=lambda r: r["key"],
        config=SortConfig(variant="baseline", max_buckets=2),
    )
    expected = sorted(records, key=lambda r: r["key"])
    assert all(a is b for a, b in zip(result, expected))
    with pytest.raises(SortLimitError):
        rnis_sort_flat(
            records,
            key=lambda r: r["key"],
            config=SortConfig(variant="baseline", max_depth=0),
        )


def test_flat_worker_does_not_silently_turn_pure_mode_into_hybrid():
    from benchmarks.sorting_bench import worker

    pure = worker(
        dict(
            values=[3, 1, 2],
            name="rnis_flat_baseline",
            warmup=1,
            sort_config=dict(max_depth=0),
        )
    )
    hybrid = worker(
        dict(
            values=[3, 1, 2],
            name="rnis_flat_hybrid",
            warmup=1,
            sort_config=dict(max_depth=0),
        )
    )
    assert pure["status"] == "skipped" and pure["execution_ns"] is None
    assert hybrid["status"] == "ok" and hybrid["metrics"]["fallback_reasons"] == {
        "max_depth": 1
    }

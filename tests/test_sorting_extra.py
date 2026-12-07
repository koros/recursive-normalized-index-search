import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from benchmarks.sorting_bench import run, worker
from benchmarks.sorting_references import (
    EXTRA_REFERENCES,
    ReferenceLimitError,
    counting_sort,
    insertion_sort,
)


@pytest.mark.parametrize("name", list(EXTRA_REFERENCES))
@settings(max_examples=100, deadline=None)
@given(values=st.lists(st.integers(-100, 100), max_size=100))
def test_extra_reference_oracles(name, values):
    original = list(values)
    assert EXTRA_REFERENCES[name](values) == sorted(values)
    assert values == original


@pytest.mark.parametrize("name", ["heap_python", "insertion_python"])
def test_arbitrary_integer_extremes(name):
    values = [10**1000, -(10**1000), 1, 0, 1]
    assert EXTRA_REFERENCES[name](values) == sorted(values)


def test_counting_range_guard_and_insertion_size_guard():
    with pytest.raises(ReferenceLimitError, match="range"):
        counting_sort([0, 10**100])
    assert counting_sort([-(10**100)] * 20) == [-(10**100)] * 20
    with pytest.raises(ReferenceLimitError, match="n > 2000"):
        insertion_sort(list(range(2001)))
    for name, values in [
        ("counting_python", [0, 10**100]),
        ("insertion_python", list(range(2001))),
    ]:
        row = worker(dict(name=name, values=values, warmup=1, sort_config={}))
        assert row["status"] == "skipped" and row["execution_ns"] is None


def test_selected_algorithms_run_and_validation():
    config = dict(
        n=20,
        distribution="uniform",
        order="random",
        seed=42,
        trials=1,
        warmup=1,
        timeout=20,
        alpha=1,
        max_depth=32,
    )
    record = run(dict(config, algorithms=list(EXTRA_REFERENCES)))
    assert {r["name"] for r in record["trials"]} == set(EXTRA_REFERENCES)
    assert all(r["status"] == "ok" and r["correctness"] for r in record["trials"])
    for names in [
        [],
        ["heap_python", "heap_python"],
        ["not-a-sort"],
        "heap_python",
        [None],
    ]:
        with pytest.raises(ValueError, match="unique supported"):
            run(dict(config, algorithms=names))


def test_active_comparisons_exclude_inflection():
    from benchmarks.sorting_bench import BENCHMARK_REFERENCES

    assert not any("inflection" in name for name in BENCHMARK_REFERENCES)
    with pytest.raises(ValueError, match="unique supported"):
        run(
            dict(
                n=20,
                distribution="uniform",
                order="random",
                seed=42,
                trials=1,
                warmup=1,
                timeout=20,
                alpha=1,
                max_depth=32,
                algorithms=["inflection_v5_python_port"],
            )
        )

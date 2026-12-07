import json

import pytest

from benchmarks.learned import ALGORITHMS
from benchmarks.learned_study import filename, load_study, make_plan, summarize


def record(seed, values, skipped=False):
    return dict(
        config=dict(distribution="uniform", n=10, seed=seed),
        workloads=dict(hits={}),
        trials=[
            dict(
                name=name,
                build_ns=value * 1000,
                lookups=dict(
                    hits=dict(skipped=True)
                    if skipped
                    else dict(batch_ns_per_query=value, latency_ns=dict(p95=value * 2))
                ),
            )
            for name in ALGORITHMS
            for value in values
        ],
        allocations={
            name: [dict(retained_bytes=value * 10) for value in values]
            for name in ALGORITHMS
        },
    )


def test_seed_summary_equal_weight_and_percentile_meaning():
    # Ten repeats of one seed must not outweigh the two other seeds.
    rows = summarize([record(7, [1] * 10), record(19, [10]), record(43, [100])])
    assert len(rows) == len(ALGORITHMS)
    for row in rows:
        assert row["metrics"]["build_us"] == dict(median=10, minimum=1, maximum=100)
        assert row["metrics"]["hits_p95_ns"] == dict(median=20, minimum=2, maximum=200)
        assert [s["seed"] for s in row["seeds"]] == [7, 19, 43]


def test_skipped_workload_is_not_zero():
    rows = summarize([record(seed, [1], skipped=True) for seed in (7, 19, 43)])
    assert all(row["metrics"]["hits_ns"] is None for row in rows)
    with pytest.raises(ValueError, match="availability"):
        summarize([record(7, [1], skipped=True), record(19, [2])])
    with pytest.raises(ValueError, match="Duplicate seed"):
        summarize([record(7, [1]), record(7, [2])])


def test_plan_complete_randomized_and_deterministic():
    plan = make_plan()
    assert plan == make_plan()
    configs = plan["experiments"]
    assert len(configs) == len({filename(c) for c in configs}) == 18
    assert {c["n"] for c in configs} == {10000, 100000}
    assert [filename(c) for c in configs] != sorted(filename(c) for c in configs)
    assert len({(c["distribution"], c["n"], c["seed"]) for c in configs}) == 18
    with pytest.raises(ValueError, match="distinct seeds"):
        make_plan(seeds=(7, 7, 19))
    with pytest.raises(ValueError, match="positive"):
        make_plan(sizes=(0,))


def test_incomplete_or_changed_plan_rejected(tmp_path):
    plan = dict(make_plan(), source_commit="0" * 40)
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="Incomplete study"):
        load_study(tmp_path)
    plan["experiments"].reverse()
    path.write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="Changed or unsupported"):
        load_study(tmp_path)

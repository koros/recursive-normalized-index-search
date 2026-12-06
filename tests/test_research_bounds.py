from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from rnis import RNIS, Fallback, Leaf, Node
from rnis.experimental import POLICIES
from rnis.ordered import OrderedAdaptiveRNIS, OrderedRNIS


@pytest.mark.parametrize("depth", [0, 3, 32, 128])
def test_geometric_chain_and_fallback(depth):
    # R > C forces every key but the maximum into bucket zero at each node.
    n, cap = 40, 4
    values = [5**i for i in range(n)]
    index = RNIS(values, max_depth=depth, max_buckets=cap)
    assert index.stats()["depth"] == min(depth, n - 1)
    assert index.stats()["nodes"] == min(depth, n - 1)
    assert list(index.items()) == [(key, 1) for key in values]
    if depth < n - 1:
        node = index.root
        for _ in range(depth):
            assert isinstance(node, Node)
            assert sum(child is not None for child in node.buckets) == 2
            node = node.buckets[0]
        assert isinstance(node, Fallback)
        assert len(node.keys) == n - depth
    else:
        assert index.stats()["fallbacks"] == 0


@settings(max_examples=100, deadline=None)
@given(
    values=st.lists(st.integers(), max_size=80),
    policy=st.sampled_from(["baseline", *POLICIES]),
    depth=st.sampled_from([0, 1, 4, 32]),
    cap=st.integers(2, 32),
    bounds=st.tuples(st.integers(), st.integers()),
)
def test_tree_budgets_and_ordered_boundary_visits(values, policy, depth, cap, bounds):
    index = (
        OrderedRNIS(values, max_depth=depth, max_buckets=cap)
        if policy == "baseline"
        else OrderedAdaptiveRNIS(
            values, policy=policy, max_depth=depth, max_buckets=cap
        )
    )
    partition_sizes, populated_edges, terminals = [], 0, 0

    def walk(node):
        nonlocal populated_edges, terminals
        if node is None:
            return 0
        if isinstance(node, Leaf):
            terminals += 1
            return 1
        if isinstance(node, Fallback):
            terminals += 1
            return len(node.keys)
        children = [child for child in node.buckets if child is not None]
        assert len(children) >= 2
        populated_edges += len(children)
        sizes = [walk(child) for child in children]
        assert max(sizes) < sum(sizes)
        partition_sizes.append(sum(sizes))
        return sum(sizes)

    n = len(Counter(values))
    assert walk(index.root) == n
    stats = index.stats()
    assert stats["depth"] <= min(depth, max(0, n - 1))
    assert stats["nodes"] <= max(0, terminals - 1)
    assert stats["nodes"] + terminals <= max(0, 2 * n - 1)
    assert stats["slots"] <= cap * stats["nodes"]
    assert sum(partition_sizes) <= n * stats["depth"]
    assert populated_edges == stats["ordered_child_refs"]
    assert populated_edges <= max(0, 2 * n - 2)
    lo, hi = sorted(bounds)
    metrics = index.range_diagnostics(lo, hi)
    k = metrics["yielded_items"]
    # Conservative check supporting the report's boundary-path argument.
    assert metrics["visited_nodes"] <= 2 * k + 2 * stats["depth"] + 1

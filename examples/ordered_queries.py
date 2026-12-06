"""Run with python examples/ordered_queries.py after installing the package."""

from rnis.ordered import OrderedAdaptiveRNIS, OrderedRNIS

values = [0, 10, 10, 65535]
index = OrderedRNIS(values, alpha=100000, max_buckets=65536)
print("Inclusive range [10, 10]:", list(index.items(10, 10)))
print("Range diagnostics:", index.range_diagnostics(10, 10))
print("Allocated bucket slots:", index.stats()["slots"])
print("Strict predecessor/successor of 10:", index.predecessor(10), index.successor(10))
print("Inclusive predecessor of 10:", index.predecessor(10, inclusive=True))
print("Gap [11, 65534]:", index.range_diagnostics(11, 65534))
adaptive = OrderedAdaptiveRNIS(values, policy="adaptive")
assert list(adaptive.items()) == list(index.items())
assert adaptive.successor(11) == index.successor(11)

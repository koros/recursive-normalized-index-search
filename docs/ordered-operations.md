# Ordered operations over static RNIS snapshots

Milestone 4 adds opt-in query classes, not a mutation of `rnis.RNIS`:

```python
from rnis.ordered import OrderedRNIS, OrderedAdaptiveRNIS

index = OrderedRNIS([1, 5, 5, 10])
assert list(index.items(2, 8)) == [(5, 2)]
assert index.predecessor(5) == (1, 1)
assert index.successor(5) == (10, 1)
assert index.predecessor(5, inclusive=True) == (5, 2)
assert index.successor(11) is None

adaptive = OrderedAdaptiveRNIS([1, 5, 5, 10], policy="piecewise")
assert list(adaptive.items()) == list(index.items())
```

## API and compatibility

`OrderedRNIS` takes the baseline constructor arguments: `values`, `alpha`,
`max_depth`, and `max_buckets`. It constructs the same tree and uses the same
membership search as `RNIS`, then adds routing metadata. `OrderedAdaptiveRNIS`
accepts the `AdaptiveRNIS` arguments, including `policy`, `segments`, and `profile`.
Existing baseline and experimental classes are unchanged; their imports and
query behavior are preserved. No class adds insertion or deletion methods.

- `items(lo=None, hi=None)` yields distinct `(key, count)` pairs in increasing
  order, with inclusive bounds and no output for reversed bounds. Invalid bounds
  raise `TypeError` when the generator is consumed, including on empty indexes.
- `predecessor(key, *, inclusive=False)` returns the greatest stored key strictly
  below the query as `(key, count)`, or `None`. Equality is allowed only when
  `inclusive=True`.
- `successor(key, *, inclusive=False)` returns the least stored key strictly
  above the query, with the same return shape and equality option.
- Neighbor keys must be exact `int` values; `inclusive` must be an exact `bool`.
  Booleans, floats, and other key types are rejected consistently, even when the
  index is empty. Multiplicities are returned but do not create extra neighbors.
- `range_diagnostics(lo=None, hi=None)` consumes the same range without retaining
  output and returns `visited_nodes`, `examined_children`, `yielded_items`, and
  `fallback_bisects`. It is a separate diagnostic query, not a timer or a count
  of CPU comparisons. Reversed ranges and empty trees visit zero nodes.
- `stats()` retains the underlying index's fields and adds `ordered_partitions`,
  `ordered_child_refs`, and `ordered_bound_refs`. These count metadata entries
  and references, not bytes. Membership `count`/`search` semantics are unchanged.

Treat the index, its root, configuration, and private metadata as read-only after
construction. Replacing the root would invalidate the metadata. Both variants
are static snapshots; structural sharing, persistence, and thread-safe updates
are not implemented.

## Range pruning and neighbors

For each partition, metadata stores a compact tuple of populated children and
parallel exact minimum/maximum key tuples. Child intervals are disjoint and
ordered because the construction mappings are monotone; minimum and maximum
keys always route to different buckets. The metadata is keyed by partition
object identity and belongs to the containing snapshot.

For an inclusive query `[lo, hi]`, binary-search child maxima for the first
child with `max >= lo` and child minima for the first child with `min > hi`.
Only that interval of populated children is traversed. No empty bucket slots or
known-disjoint child intervals are scanned during a query. Terminal sorted
fallbacks use bisection and yield by index, avoiding copied tuple slices.

A strict predecessor chooses the last child whose minimum is below the query;
a strict successor chooses the first child whose maximum is above it. Inclusive
queries change the relevant bisect boundary. The chosen child contains at least
one qualifying key by construction, so the search follows exactly one path and
never scans sibling slots. A sorted fallback finishes with one bisect; a leaf
checks its key. Queries beyond the global range return the appropriate extreme
or `None`, following the same rules.

## Costs and evidence

Metadata preparation scans the already-built tree, including its allocated
bucket slots, once. Extra storage is proportional to populated child references:
one child reference and two bound references per populated edge, plus tuple and
dictionary overhead. Existing sparse bucket storage remains allocated. These
classes trade construction time and memory for ordered-query pruning; no blanket
latency improvement is claimed.

Under unit-cost comparisons, a neighbor query costs the sum of `log(q+1)` over
its path, where `q` is the populated fanout, plus terminal fallback bisection.
Range work depends on the visited partitions, bisections, and emitted distinct
pairs. It avoids full slot scans, but no distribution-independent logarithmic
height is asserted. Arbitrary-precision integer comparison costs still matter.

A regression case constructs three distinct keys in 65,536 root bucket slots.
The point query `[10,10]` visits one populated child and two nodes total; the gap
`[11,65534]` visits no children. The baseline range method loops over all root
slots for those intersecting bounds. These are operation-count observations,
not measured wall-clock speedups. Run:

```sh
python examples/ordered_queries.py
python -m pytest tests/test_ordered.py
```

Counter/bisect property tests cover baseline and all five mapping policies,
empty/singleton/duplicate-heavy inputs, huge signed integers, open and reversed
ranges, boundary equality, invalid query types, and forced sorted fallbacks.
The underlying baseline tree and membership results are checked for parity.

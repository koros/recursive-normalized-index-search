# Buffered multiset updates

`from rnis.buffered import BufferedRNIS` is an opt-in mutable layer over immutable
ordered RNIS snapshots. The static `RNIS`, `OrderedRNIS` and adaptive mapping
implementations are unchanged. This is a correctness-first implementation of
explicit synchronous rebuilds; no dynamic performance advantage is claimed.

```python
from rnis.buffered import BufferedRNIS

index = BufferedRNIS([1, 1, 8])
assert index.insert(3, 10**100) == 10**100
assert index.delete(1) == 1
snapshot = index.items()  # Captures now, before the first next().
assert index.rebuild() == 3  # Two writes, then one publication.
index.delete(8)
assert list(snapshot) == [(1, 1), (3, 10**100), (8, 1)]
assert list(index.items()) == [(1, 1), (3, 10**100)]
```

## Public API

| Operation | Contract |
| --- | --- |
| `BufferedRNIS(values=(), alpha=1.0, max_depth=32, max_buckets=65536)` | Same value and configuration validation as the static baseline; initially generation 0 |
| `count(key)` | Visible multiplicity, or zero |
| `insert(key, count=1)` | Add exactly `count` copies; return resulting multiplicity |
| `delete(key, count=1)` | Remove exactly `count` copies; return remaining multiplicity; insufficient copies raise `KeyError(key)` without changing state |
| `items(lo=None, hi=None)` | Iterator over distinct `(key, count)` pairs in ascending order, inclusive bounds; reversed bounds return an empty iterator |
| `predecessor(key, inclusive=False)` | Largest visible pair below key; equality allowed with keyword `inclusive=True`; `None` if absent |
| `successor(key, inclusive=False)` | Smallest visible pair above key; equality allowed with keyword `inclusive=True`; `None` if absent |
| `rebuild()` | Build, validate and publish a fresh base; return resulting generation; a zero-delta call is a no-op |
| `generation` | Read-only integer; increments once per successful insert/delete and once per nonempty-delta rebuild |
| `stats()` | Fresh structural dictionary: `generation`, `base_distinct`, `delta_keys`, `delta_cache_ready`, and underlying ordered `base` statistics |

Keys and non-`None` bounds must be exact Python integers; booleans and floats
raise `TypeError`. Update counts must be positive exact integers; invalid counts
raise `ValueError`. `inclusive` must be a boolean and is keyword-only. Range
validation occurs at `items()` call time. No `discard`, automatic rebuild,
background worker, persistence, or baseline-style bucket-step `search` is added.

## State and rebuild invariants

The visible count is `base.count(key) + delta.get(key, 0)` and never negative.
Zero delta entries are removed. Fully deleted base keys retain negative deltas
until cancelled or rebuilt. Base nodes and ordered routing metadata never change
in place. A private count-pair builder reuses the baseline `_build` mapping and
ordered metadata preparation, validating unique ascending keys and positive
counts. Rebuild storage and work depend on distinct keys, without expanding
large multiplicities into individual values. Its structure and search behavior
are tested for parity with ordinary static construction.

Rebuild merges positive visible pairs into a fresh candidate, checks the
candidate's full ordered contents, then publishes the candidate, empty overlay,
empty sorted-key cache, generation and base-distinct count while holding the
lock. A build or validation failure leaves the old base, overlay, cache and
generation intact. Old iterators can retain old bases after publication; this
is intentional and increases peak memory.

A successful write advances generation even if it cancels an earlier delta.
If cancellation leaves an empty overlay, a subsequent rebuild does nothing.
Ordered-cache warming never advances generation. `base_distinct` describes the
base, including keys hidden by tombstones; it is not the current visible size.
`delta_keys` is not an estimate of bytes or a calibrated rebuild threshold.

## Snapshot and locking semantics

One reentrant lock protects each instance's public operations. Point reads,
writes, neighbors, statistics and rebuild construction/publication hold the
lock through completion. Writers and readers wait during rebuilding. A waiting
writer applies to the newly published state; no captured delta is cleared after
allowing newer writes to proceed. Background construction is not implemented.

`items()` captures an immutable base reference and a copy of matching delta
pairs under the lock, then releases the lock before returning its iterator.
Changing the instance, rebuilding it or deleting all its keys cannot alter that
iterator, even before its first `next()`. Iteration does not retain the instance
lock. Separate API calls are separate snapshots; a `count` followed by `items`
is not a multi-operation transaction. Locks protect in-process threads, not
process sharing or crash recovery.

## Costs and open measurement work

With `d` distinct delta keys, the first ordered query after the delta key set
changes sorts those keys in `O(d log d)` time and `O(d)` space. Changing only a
stored delta count preserves the ordering cache. Range capture copies only the
matching overlay pairs after two bisections; iteration merges those pairs with
the base's pruned range traversal. It can visit tombstoned base keys even when
few visible items remain.

Point operations add an expected constant-time dictionary access to the static
count cost. Neighbors scan overlay candidates and may repeat static descents
past fully hidden base keys; deletion-heavy cases can degrade to many descents.
These are structural cost descriptions under unit-cost arithmetic, not latency
guarantees for huge integers or measured speedups. `stats()` traverses the base.

Rebuild holds the lock while sorting, merging, building and validating. Peak
memory includes the old base, delta, merge buffers, new tree and metadata, plus
any bases retained by iterators. Update/first-query/warm-query/rebuild latency,
overlapping peak memory, tombstone work and rebuild policies remain to be
measured under equivalent dynamic baselines. See the [policy design](update-design.md).

## Verification

```sh
python -m pytest --no-cov tests/test_buffered.py
python examples/buffered_updates.py
```

Hypothesis state machines compare inserts, valid/invalid deletes, explicit
rebuilds, ranges, neighbors and captured iterators against `Counter`. Focused
tests cover huge counts, count-pair/static parity, extrema, empty publication,
cache invalidation, failure injection and a deterministic writer/rebuild
interleaving using events rather than timing sleeps.

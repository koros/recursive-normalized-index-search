# Insertion, deletion, and rebuild design

This is a proposed next-layer design, not an implemented update API or a
performance claim. Milestone 4 implements ordered queries and records this
update plan. The original static `RNIS`, experimental mappings, and ordered
snapshots remain unchanged. Any future mutable class must have a separate name
and explicit multiset semantics.

## Preserve immutable snapshots

A future `BufferedRNIS` could own an immutable ordered base snapshot, a signed
per-key delta map, and a generation number. The delta is defined relative to its
base: `visible_count(k) = base.count(k) + delta.get(k, 0)`. Every published state
must have nonnegative visible counts. Remove zero delta entries; retain negative
entries only when the base contains sufficient copies. The base tree and its
routing metadata never change in place.

Proposed operations:

- `insert(key, count=1)` adds copies. Both parameters require exact integers,
  with positive `count`; booleans are rejected.
- `delete(key, count=1)` removes exactly that many copies, raising `KeyError`
  without changing state if insufficient copies exist. An explicit future
  `discard` could offer different semantics; do not silently clamp deletion.
- `count`, inclusive ranges, and strict/inclusive neighbors see the combined
  state. A key whose visible count reaches zero is absent, including for ranges
  and neighbor queries. Reinsertion restores it with the correct count.

Duplicate-heavy sequences must change multiplicity without expanding copies
into an intermediate list. Input rejection and failed deletions must leave the
base, delta, and generation unchanged. Configuration validation should mirror
its underlying static builder.

## Ordered overlay queries

A hash delta alone is insufficient for efficient ranges. Maintain or lazily
cache a sorted view of its nonzero keys, invalidated on a key-changing update.
The first ordered query after invalidation pays its sorting cost; report this
separately from warm ordered-query latency.

Range iteration merges the base's pruned ordered iterator and sorted delta keys,
adds counts for equal keys, and suppresses zero totals. A query must capture one
base/delta generation before creating its iterator; concurrent mutations must
not alter the sequence being iterated. Capture may require a copied overlay or
another persistent representation. Its cost belongs in query latency and memory.

Neighbors compare candidates from both sources, skipping base keys fully hidden
by negative deltas. A direct implementation may need to advance past many
tombstoned base keys. Document that degradation; it is not bounded by a single
static-tree descent. Rebuilds or additional rank/visibility metadata may be
needed for deletion-heavy workloads. The current static ordered API provides
building blocks, not a proof of efficient dynamic neighbors.

## Rebuild policy candidates

Rebuild into a fresh snapshot when one or more explicit budgets is exceeded:

1. **Distinct delta keys:** compare `len(delta)` to
   `max(min_delta_keys, ceil(delta_ratio * max(base_distinct, 1)))`.
   The positive floor prevents rebuild-on-every-update for an empty/tiny base.
2. **Overlay memory:** an explicit byte budget, with a documented estimation
   method. Python object allocation and shared-key accounting must be measured;
   key count alone is not a byte measurement.
3. **Query degradation:** a budget for hidden base keys skipped during neighbors
   or overlay sorting/merging work. Use observed operation counts first; do not
   call a collision proxy a calibrated latency model.
4. **Update history:** an optional operations-since-rebuild cap for repeatedly
   edited keys, even when the distinct delta stays small.

Ratios, floors, and budgets must be configurable and chosen from experiments;
none is recommended as a validated default here. A synchronous explicit
`rebuild()` should be the first implementation, before automatic or background
rebuilding. A wall-clock age trigger requires an injected monotonic clock for
reproducible tests and must not rebuild merely because a read occurred.

## Rebuilding and publication

Capture the base and delta of generation `g`, merge positive `(key, count)`
pairs, build a new tree and ordered metadata, validate its contents, then publish
the complete new state and clear the captured delta as one coordinated change.
Build failures must retain the previous valid state. Peak memory includes old
base, overlay, merge buffers, new tree, and new metadata simultaneously.

The existing constructors consume individual values. A future internal builder
from validated positive count pairs is therefore required to rebuild without
expanding large multiplicities. Introduce it in the new implementation with
parity tests; do not silently alter the original `RNIS` builder. Candidate pairs
must be unique and sorted if the builder relies on those invariants.

Start with a single writer protected by an explicit lock. Readers acquire a
consistent snapshot according to a documented synchronization protocol. Do not
assume that replacing a Python attribute alone makes a compound operation safe.
A background rebuild would additionally need to preserve updates newer than
`g`, by generation-checked publication with retry or a separate post-capture
log. Simply clearing the current delta after a background build would lose
writes and is forbidden. Persistence/crash recovery requires a separate design.

## Validation and measurements before shipping

Use a Hypothesis state machine against `Counter`, applying inserts, successful
and failed deletes, explicit rebuilds, and ordered queries. Check invariants
after every step. Include deleting/reinserting extrema, repeated edits to one
key, huge multiplicities, deletion of all data, empty-base thresholds, invalid
configuration, iterator snapshots, and injected rebuild failures.

For concurrency, deterministically interleave capture, writes, build completion,
and publication; prove newer writes are retained. Check generation changes and
snapshot iterators without relying on timing sleeps. Background rebuilding must
remain out of scope until these semantics are implemented and verified.

Measure separate update, first-ordered-query, warm-query, and rebuild costs;
report latency percentiles, peak overlapping memory, tombstone skips, sorted
cache work, and rebuild frequency across mixed workloads. Compare explicit
rebuild, threshold-triggered rebuild, sorted arrays/maps, and established dynamic
indexes using equivalent implementations. Native ALEX comparisons remain in the
performance work; architectural notes are in `related-work.md`.

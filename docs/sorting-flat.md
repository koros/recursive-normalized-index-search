# Experimental flat-buffer RNIS-Sort

The baseline [sorting API](sorting.md) is unchanged. Profiling recorded in
`benchmarks/results/rnis-sort-profile/profile.json` identified tuple decoration,
bucket-list allocation and terminal generator work before this implementation
was written. `rnis.sorting_flat.rnis_sort_flat` is an opt-in response to those
costs, not a silent replacement for `rnis_sort`.

```python
from rnis.sorting import SortConfig, SortMetrics
from rnis.sorting_flat import rnis_sort_flat

stats = SortMetrics()
assert rnis_sort_flat([8, 1, 5, 3, 10], metrics=stats) == [1, 3, 5, 8, 10]
records = [(2, "a"), (1, "b"), (2, "c")]
assert rnis_sort_flat(records, key=lambda r: r[0]) == [(1, "b"), (2, "a"), (2, "c")]
pure = rnis_sort_flat([3, 1, 2], config=SortConfig(variant="baseline"))
```

## API and compatibility boundary

The function accepts the same `values`, keyword-only `key`, `SortConfig` and
optional resettable `SortMetrics`, and returns a fresh list. Exact integer key
validation, one key extraction per record, stable equal-key order, input limits,
root depth zero, pure-mode guard errors and hybrid fallback policy are retained.
The original baseline function and `SortConfig` defaults are unchanged.

Select the layout explicitly:

```sh
rnis sort --values '8,1,5,3,10' --layout flat --variant hybrid
python -m benchmarks.sorting_bench --n 1000 --trials 3 \
  --algorithms rnis_baseline rnis_hybrid rnis_flat_baseline rnis_flat_hybrid sorted_builtin \
  --output /tmp/rnis-layout-smoke.json
```

The original CLI layout remains `buckets`. Historical seven- and ten-entry
comparison defaults remain unchanged. Flat has distinct benchmark names and is
not enabled for old baseline measurements.

`max_bucket_slots` retains the same cumulative logical bucket count B per
partition. For the old layout it counts bucket headers; for flat it budgets
histogram/cursor entries. It is neither actual allocated-reference count nor a
byte/RSS limit. Completed partition/terminal/fallback diagnostics match the old
layout, except `index_calculations` is twice as large: one pass counts buckets,
the second scatters. On a guarded failure, partial diagnostics may differ because
singleton regions are finalized earlier; callers must check `completed`.

## Construction and stability

The working record list is private. Integer-only mode aliases keys to that list,
avoiding `(key, value)` tuples and a second key vector. Keyed records use parallel
cached-key and record vectors. Scatter buffers are allocated lazily on the first
actual partition and reused. Python lists hold references; this is not a packed
native integer representation.

For each nonuniform region:

1. Find min/max cached keys and calculate exactly the baseline B.
2. Build a histogram with the exact integer normalized index.
3. Convert histogram counts to exclusive starting offsets in the same vector.
4. Scatter in input order into reusable buffers, advancing each bucket cursor.
5. Copy the completed region back. Cursors now equal bucket ends, which define
   disjoint contiguous child regions.
6. Queue nontrivial children in reverse order for ascending-bucket DFS. A
   singleton is already finished; it needs no task tuple or min/max generator.

The shortcut for the maximum endpoint (`position == B` becomes B-1) is identical
to the baseline clamp because cached keys lie within the computed min/max range.
Input-order scatter preserves equal-key order. Monotone routing orders separate
buckets, and stable local fallbacks order terminals. No comparison merge occurs
between buckets. Keyed fallback sorts cached `(key, record)` pairs; it never calls
the user's key function again. Integer fallback sorts integer references directly.

## Costs and limits

Under unit-cost arithmetic, partition work remains O(n*(H+1)+S), with two index
calculations per participating record. Fixed-depth hybrid with the default
built-in fallback retains conditional O(n*(D+1)+S+n log(n+1)) work; insertion
fallback may be quadratic. This is not a new distributional expected-time bound.

Disjoint pending regions, working/scratch vectors and local slices use O(n)
references. The current cursor vector uses O(Bmax) entries, and task/index objects
add Python overhead. Keyed mode needs both record and key buffers. Prefix offsets
are Python integers; key and offset bit costs are outside a reference-count space
formula. Previously allocated scatter buffers may hold stale references until
function return. Huge user keys, callback-produced keys, tuple freelists, allocator
overhead and process RSS are not captured by a simple slot count.

The [seed-level experiment](rnis-sort-layout.md) reruns all four RNIS modes and
production built-in sorted together, with separate timing, ordinary tracemalloc
and diagnostic passes. Keyed-record correctness is tested, but its runtime is not
part of that integer-only study. Profiler timings and line-traced allocation
snapshots are diagnostic passes and are never used as speedup measurements.

The experiment bundles storage changes, singleton handling and direct integer
fallback. Individual ablations and physical cache profiling remain future work;
a runtime change alone does not prove a cache-locality improvement.

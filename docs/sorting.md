# RNIS-Sort: first standalone implementation

Use the existing repository. `rnis.sorting.rnis_sort` is an allocating, stable
recursive distribution sort. It retains every record and uses partition record
count for bucket sizing. The static search index aggregates duplicates and uses
distinct-key count; no search module or historical comparator was rewritten.
The earlier `benchmarks.algorithms.recursive_distribution_sort` remains a separate,
unchanged reference. These mechanisms overlap; RNIS-Sort is not claimed novel.

```python
from rnis.sorting import SortConfig, SortMetrics, rnis_sort

assert rnis_sort([8, 1, 5, 3, 10]) == [1, 3, 5, 8, 10]
records = [{"key": 2, "id": "a"}, {"key": 1, "id": "b"}, {"key": 2, "id": "c"}]
metrics = SortMetrics()
result = rnis_sort(records, key=lambda row: row["key"], metrics=metrics)
assert [row["id"] for row in result] == ["b", "a", "c"]
assert metrics.key_evaluations == 3
pure = rnis_sort([3, 1, 2], config=SortConfig(variant="baseline"))
```

## API and resource semantics

`rnis_sort(values, *, key=None, config=None, metrics=None)` returns a new list.
Values or extracted keys must be exact integers; booleans, floats and integer
subclasses are rejected. Successful calls evaluate a supplied key function once
per record. Equal-key records retain identity and input order, including with
hybrid fallback. The function never mutates the source collection; consuming an
iterator and side effects from a user key function cannot be undone on failure.

| SortConfig field | Default | Meaning |
| --- | ---: | --- |
| `variant` | `"hybrid"` | `"baseline"` partitions only; `"hybrid"` may use local fallback |
| `alpha` | `1.0` | Positive finite integer/float allocation factor; booleans rejected |
| `max_depth` | `32` | Nonnegative maximum partition depth; root is zero |
| `min_partition_size` | `32` | Hybrid-only small-partition threshold; zero disables this trigger |
| `max_buckets` | `65536` | Per-partition cap, at least two |
| `max_bucket_slots` | `1000000` | Cumulative bucket-list-header allocation budget, not retained slots or bytes |
| `max_items` | `1000000` | Maximum accepted input records; zero permits only empty input |
| `fallback` | `"timsort"` | Stable built-in local sort or educational stable `"insertion"` |

Configuration errors raise `ValueError`; noninteger keys or invalid API object
types raise `TypeError`. Exceeding `max_items` raises `SortLimitError` for both
variants. A stream may be advanced by one extra element when detecting its limit.
A nonuniform pure baseline partition at a depth/bucket guard raises
`SortLimitError`, without silently becoming a hybrid. The hybrid sorts that
partition using its configured fallback. Empty, singleton and uniform partitions
need no buckets or fallback and succeed even with zero depth/bucket budget.

These are logical allocation/work guards, not a process-memory/RSS cap. Python
object overhead, output, key storage and arithmetic temporaries still consume
memory. Use an external process/container limit for a hard byte limit. The
benchmark runner additionally caps dataset size and subprocess elapsed time.

A supplied `SortMetrics` is reset after API argument validation. It reports
accepted input records, key calls, partition nodes, mathematical index
calculations, cumulative allocated/occupied/empty bucket slots, collision items
(`partition size - occupied buckets`, summed over partitions), maximum depth,
terminal partitions and record-weighted terminal depths, fallback items/reasons,
and completion/guard status. Values on failure describe partial work. It does
not pretend to count all comparisons, Python allocations, record movements or
cache misses. Instrumentation is optional and separately timed in benchmarks.

## Correctness and bounds

For a nonuniform partition of `m` records, use
`B = max(2, ceil(min(max_buckets, alpha*m)))` and exact integer
`I(x) = min(B-1, (x-lo)*B // (hi-lo))`. This is monotone in integer `x`.
Consequently every key in bucket i is no larger than every key in bucket j for
i < j. Input-order append preserves equal-key order, and equal keys always take
the same bucket. Empty/singleton/uniform terminals and stable local fallbacks
preserve that invariant. Increasing-bucket traversal therefore yields the sorted
input multiset without a comparison-based merge between buckets.

Minimum and maximum keys go to different buckets, so each nonuniform child
has fewer distinct keys. Pure partitioning terminates in at most `u-1` levels
for `u` distinct keys if resource guards permit it. An explicit DFS work stack
avoids Python call-stack exhaustion; guards remain necessary to bound work.
For a partition, `T(m) = O(m+B) + sum T(mi)` under unit-cost integer arithmetic.
With actual depth H and cumulative bucket slots S, partition work is
`O(n*(H+1)+S)`. Skewed geometric keys can force long chains; no general linear
expected-time result follows from normalization alone.

The default hybrid's fixed depth cap D bounds partition work by
`O(n*(D+1)+S)`, with at most `O(n log(n+1))` aggregate built-in fallback work.
A linear bound on S additionally needs a fixed cap or a fixed alpha under an
appropriate numeric computation model; it is not a universal distributional
claim. Selecting insertion fallback admits quadratic fallback work. Explicit
stack traversal releases parent bucket collections before processing children;
disjoint pending partitions and the output use O(n) references, plus O(Bmax)
current bucket headers and O(n) task/header references. This is a reference-count
space description, not a byte/RSS claim. Huge-integer arithmetic has bit costs
outside these unit-cost formulas, and materialized keys may dominate memory.

## Precedents and remaining work

This is a recursive bucket/distribution-sort reference with stronger API and
resource contracts. It does not implement Flashsort's accumulated class bounds
and in-place cycle permutation. The [author's Flashsort overview](https://www.neubert.net/FSOIntro.html)
describes those steps and a final local sort; its headline bounds are not
transferred here. [Python's sorting documentation](https://docs.python.org/3/howto/sorting.html)
defines the stable key-based behavior used by the local built-in fallback.
See the existing [related-work review](related-work.md). Verified Proxmap and
learned-sort implementations, extended distribution analysis, native/flat
variants, unified rank/select, and parallel/GPU work remain open milestones.

## Run

```sh
pip install -e '.[dev,benchmark]'
rnis sort --values '8,1,5,3,10' --variant baseline
rnis search --values '8,1,5,3,10' --target 5
rnis benchmark sorting --profile quick --output-dir /tmp/rnis-sorting
python -m benchmarks.sorting_sweep --output-dir /tmp/rnis-sorting --resume
python -m benchmarks.sorting_report --write
python -m benchmarks.sorting_report --check
```

Benchmark/plot commands need the research checkout. Only the bounded quick
sorting profile is implemented; other profiles and the full proposed CLI remain
roadmap items. `rnis plot --input benchmarks/results/sorting` regenerates the
sorting report and figures under `docs`; `--check` audits instead. Six existing
value distributions and six separate ordering modes are supported. The first
suite uses random ordering, seed 42, sizes 100/1000, three trials and one warmup.
Timing excludes common input copying, generation and validation; input copying
is separately recorded, while algorithm-internal copies/decorations remain timed.
Memory and RNIS diagnostics use separate validated passes. Generic bucket,
quick, merge and bounded signed-offset radix references are Track A; built-in
`sorted()` is labeled production Track B. No pure-Python/native comparison
isolates algorithmic efficiency. [Generated results](sorting-results.md) include
raw JSON, trial variability, CSV, static HTML and PNG/SVG/PDF figures.


## Expanded sorting comparison

The separate [ten-entry comparison](sorting-comparison.md) adds educational heap,
dense counting and insertion sorts without changing the original seven-entry
cohort. It compares 1,000/10,000-record inputs in four orders across uniform,
duplicate-heavy and huge-outlier datasets. All interfaces return fresh lists;
heap/insertion operate on an internal copy. Dense counting uses an offset array
and rejects spans beyond `min(1000000, max(256, 32*n))`; insertion rejects n > 2000.
These are declared experimental limits, not universal algorithm restrictions.

```sh
python -m benchmarks.sorting_comparison --run --directory /tmp/rnis-comparison
python -m benchmarks.sorting_comparison --run --resume --directory /tmp/rnis-comparison
python -m benchmarks.sorting_comparison --write
python -m benchmarks.sorting_comparison --check
```

The suite takes multiple minutes on some machines because memory and warmup
passes are separate. It preserves raw timings/skips and generates CSV plus
PNG/SVG/PDF comparisons; no physical-memory or cache measurements are implied.
For individual runs, `benchmarks.sorting_bench --algorithms` explicitly selects
supported algorithms; omitting it retains the original seven-algorithm default.


## Current focus

Active development and comparisons focus on RNIS baseline/hybrid and the
established sorting references above. Inflection is retired from the active
registry, command-line choices, routine tests and CI. Its full historical
measurements and source adapters remain in the
[experiment archive](archived-experiments.md).

For the next RNIS performance step, profile bucket allocation, decorated-record
storage and terminal processing against the current baseline before optimizing.
Keep timing, memory and diagnostic passes separate and retain unfavorable results.

The opt-in [flat-buffer API](sorting-flat.md) now implements that experiment.
The original `rnis_sort` and default `buckets` CLI layout remain unchanged.

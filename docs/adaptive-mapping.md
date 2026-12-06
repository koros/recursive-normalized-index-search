# Experimental adaptive mapping

`from rnis.experimental import AdaptiveRNIS` opts into a separate experimental
implementation. `rnis.RNIS` and its original mapping are unchanged. The variants
inherit its static multiset API, configuration validation, ordered range
iteration, and depth-limited sorted fallback. No update operations are added.

```python
from rnis.experimental import AdaptiveRNIS

index = AdaptiveRNIS([1, 2, 2, 100], policy="adaptive", segments=8)
assert index.count(2) == 2
```

## Models

Let `d = key - lo`, `R = hi - lo`, and `B` be the node's bucket count.
All models map the endpoints to 0 and `B-1` and clamp external inputs. The
search path rejects external keys before model evaluation.

- `linear`: `min(B-1, d*B//R)`, identical to the baseline partition rule.
- `sqrt`: `min(B-1, isqrt(d*B*B//R))`. This exactly implements the floor of
  `B*sqrt(d/R)` using integer arithmetic. It expands the low end of a range.
- `log`: a fixed-point, piecewise linear approximation to `log2(1+d)`,
  normalized by the same transform of `R`. With `v=d+1`, `e=floor(log2(v))`,
  and `S=2**32`, its coordinate is `e*S + ((v-2**e)*S//2**e)`.
  This is **not** a floating-point logarithm or an accuracy-bounded learned
  model. Quantization creates plateaus, but cannot reverse ordering. It is
  biased toward the low end; a reflected logarithm is not included.
- `piecewise`: sort the distinct keys and select up to `segments+1` anchors
  evenly spaced in distinct-key rank, always including the endpoints.
  Interpolate rank between adjacent anchors, then scale to buckets. Integer
  numerator/denominator arithmetic avoids float rounding at joins. The segment
  budget is an exact integer in [1,128], capped by `distinct_count-1`. This is
  an empirical quantile transform, **not PGM**: there is no error guarantee.

All transforms are nondecreasing. For log, the coordinate is nondecreasing
within each power-of-two interval and agrees at its joins. Sqrt preserves order
under integer division and integer square root. Piecewise slopes are positive
and neighboring segments agree at shared anchors. Scaling, flooring, and
clamping preserve monotonicity. Endpoint separation ensures every populated
child has fewer distinct keys, and the original depth cap still forces
termination. Large-integer operation costs are not constant.

## Adaptive selection and cost

`policy='adaptive'` tries linear, log, sqrt, and piecewise at **every** partition
node, and minimizes `sum(bucket_distinct_count**2)`. This corresponds to the
expected destination group size under uniform sampling of distinct keys,
multiplied by node distinct count. It is a collision proxy, not predicted
latency, total depth, memory, or workload-weighted cost. Ties follow the listed
model order deterministically. A per-node optimum does not guarantee a globally
optimal tree. Fixed policies use the same experimental node framework; the
linear variant is an overhead control against the original baseline.

Selection fits the piecewise anchors by sorting, evaluates every candidate on
every distinct key, allocates candidate assignments, scores occupancies, and
keeps the best assignment for construction. All of this is included in ordinary
build timing and traced peak allocations. Lookup performs only the stored model;
it never fits or selects a new model. Piecewise evaluation adds an anchor bisect
and interpolation arithmetic; sqrt/log have their own integer costs. Fewer
collisions can therefore cost more time or space.

`profile=True` additionally times each node's fit/select interval, summed into
`model_selection_ns`. For fixed policies this measures fitting, assignment,
and scoring overhead too. Profiling is disabled in primary timings, and its
separate builds include timer overhead. `build_model_evaluations` counts
candidate-key evaluations (four per distinct key per partition for adaptive,
one for fixed), not queries. Statistics also report selected model counts,
anchor counts, maximum bucket load, and a histogram of bucket occupancy in
**distinct keys**, with zeros for empty slots. Histogram totals equal allocated
slots; a key contributes at each partition level it traverses.

With unit-cost integer arithmetic, let `N` be input records, `n` distinct keys,
and `d` the depth cap. Counting has expected `O(N)` cost. A conservative adaptive
construction bound is `O(N + n*d*log n)` because piecewise fitting may sort at
each level; it is not a linear-time construction guarantee. Lookup adds at most
`O(log segments)` anchor-search cost per piecewise node to traversal and terminal
fallback search. Bit complexity and memory layout need separate analysis.

## Run, inspect, and plot

```sh
python -m benchmarks.run --experimental --segments 8 --distribution exponential --n 1000 --queries 1000 --trials 5 --output benchmarks/results/adaptive-example.json
python -m benchmarks.adaptive
python -m benchmarks.plot benchmarks/results/adaptive/*.json --output-dir benchmarks/plots/adaptive --metrics build_ms hits_batch_ns retained_bytes depth occupied_slot_fraction root_model_p50_ns model_selection_ns
```

The adaptive sweep defaults to sizes 100 and 300, five distributions, 100 queries
per workload, three trials, and seed 42. It includes a generic allocating
recursive distribution-sort reference followed by Python binary search. That
reference retains duplicates, uses baseline linear partitioning, and falls back
to built-in sorting at the depth limit; it is not a named published sorter.

Raw JSON adds mapping diagnostics and structural stats without changing schema
version 1's existing fields. The default five-algorithm suite remains unchanged
unless `--experimental` is supplied; `--segments` applies only to experiments.
Old archived files still plot, but the plotter rejects mixed experimental/default
configs and incompatible segment budgets. Source hashes distinguish old results.

Separate diagnostics rebuild each RNIS variant with selection profiling and time
root-model evaluation on input records, retaining every sample. These root-only
measurements include wrapper and clock costs and are not whole-tree lookup
latencies. End-to-end build/lookup and allocation measurements remain primary.
Timer instrumentation and diagnostics never overlap primary timings or tracing.

See [methodology](benchmarks.md) for warm-cache queries, gap-uniform misses,
allocation accounting, and error-bar definitions, and [related work](related-work.md)
for verified IST/PGM/RMI/ALEX and sorting comparisons. Native head-to-head
measurements with those indexes have not been performed.

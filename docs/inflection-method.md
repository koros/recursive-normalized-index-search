# Including the supplied Inflection Sort

> Archived at the user’s request. This is historical methodology, excluded from
> active comparisons and CI. Rerun instructions below refer to the recorded
> historical source, not the current active registry. See the
> [archive index](archived-experiments.md).

The user requested `/Users/koros/Desktop/SANDBOX/inflection-sort` in the runtime
comparison. It is a JavaScript educational prototype with five generator-based
versions. The repository is left unchanged at commit
`187f817ddecd988d5444676d4cfe4e8f770a2e17`. Its
[original algorithm source](https://github.com/koros/InflectionSort/blob/187f817ddecd988d5444676d4cfe4e8f770a2e17/docs/algorithms.js)
is pinned by Git revision and SHA256 in `benchmarks/inflection-source.json`.
No project license has been selected; the supplied upstream has no LICENSE file.

## What is timed

The original `sortSteps` emits copied arrays, run descriptors, counters and
partial output on every animation step. The original README explicitly says
these snapshots are unsuitable for timing. Timing the generator would compare
visualization overhead with the other sorts' core loops.

Two clearly separated tracks address that problem:

1. **Python reference track:** `benchmarks.inflection.inflection_v5` is a
   trace-free port of the default V5. It validates exact Python integer keys,
   copies the input, detects disjoint strict-descending/nondecreasing runs,
   traverses descending runs backwards, merges all heads with a cached balanced
   tournament and copies output back. Tie winners come from the earlier run.
   It retains the single-run reversal fast path and the output/copy-back work.
   It does not add run-length heuristics, heaps, galloping, adaptive merge
   scheduling or comparison-sort fallbacks. It is labeled as a port, never as
   original JavaScript runtime. All eleven Python comparison implementations
   are rerun together in a new cohort rather than reusing earlier timings.
2. **Native JavaScript track:** `benchmarks/inflection-runtime.mjs` removes
   yields, frame snapshots and counters from all five supplied variants while
   keeping their run detection, reversal policy, merge widths, tournament ties
   and copy-back loops. Numeric Node built-in sorting is a same-runtime
   production reference. Node/V8 versions, flags and the exact adapter hash are
   recorded. Native results are not pooled into a Python algorithm ranking.

Default V5 Python preserves the original comparisons/merge structure but uses
Python lists, integers and interpreter operations. Matching outputs does not
establish identical instruction counts or tuned performance. No novelty claim
or universal speedup follows from these adaptations.

## Equal inputs and unsupported cases

The new cohort repeats the 24 preceding comparison configurations: seed 42,
three trials, one warmup; n=1,000/10,000; uniform, duplicate-heavy and a dense
cluster plus `10**100`; random, ascending, descending and nearly sorted order.
Python uses the unchanged exact integer datasets. JavaScript requires exact
safe-integer keys; the huge-outlier dataset is explicitly skipped before any
numeric coercion, including for Node's reference sort. There is no clipping,
rescaling or replacement outlier. Both the Python bridge and Node timing entrypoint enforce that
benchmark domain. The trace-free JavaScript sort itself retains the original
finite-number API; only integer benchmark inputs are compared here.

V1 is capped at 2,000 items as an explicit policy for the potentially quadratic
prefix-merge reference; this includes ordered 10,000-item inputs even though its
ordered fast path is linear. Its smaller-size rows remain visible. Existing
counting/insertion/radix/quick guards are unchanged. A skipped row has null time,
not a zero-speed result. The Python port handles arbitrary integer widths,
including the original outlier. Integer-only tests do not measure record stability.

## Timing, memory and interpretation

Each runtime uses fresh subprocesses, warmup, randomized per-trial algorithm
order and untimed output/input-mutation validation. Node versions run in a
separate phase with their own randomized order. Common input copying is timed
separately; copies inside the algorithm remain in sort time. Python's
tracemalloc memory and RNIS diagnostics remain separate passes. Node memory is
uncollected (null), not inferred from Python measurements or process RSS.

Node uses `performance.now()` with elapsed milliseconds converted to nanoseconds;
that conversion is not a claim of nanosecond timer precision. It is launched
with `--expose-gc` and forced GC before the timed pass, while V8 may collect during
sorting. Python disables GC during its timed pass. Node JIT warmup and possible
deoptimization are not eliminated by one warmup. CPU placement/frequency and
system activity are not controlled. Three-trial min–max error bars describe
observed variability, not confidence intervals; one seed is not a multi-seed
statistical study. Cross-runtime differences include interpreter, JIT, data
representation and GC, so cannot be credited solely to the sorting algorithm.

## Verification and reproduction

The original five `node:test` tests pass under an explicit Node 24 executable.
The environment's older Node 14 cannot run `node --test`; set `RNIS_NODE` to a
supported executable rather than treating that environment failure as an
algorithm failure. Independent tests exhaust ternary arrays through length 7,
exercise seeded arrays and numeric validation for all trace-free JS variants.
Differential tests compare them with the pinned original animation generator,
and compare the Python port's outputs with original V5. Hypothesis tests verify
the Python port against sorted() on arbitrary integer lists and run boundaries.

```sh
RNIS_NODE=/path/to/node24 python -m pytest --no-cov tests/test_inflection.py tests/test_inflection_comparison.py
RNIS_INFLECTION_SOURCE=/path/to/InflectionSort python -m benchmarks.inflection_comparison --run --directory /tmp/inflection-comparison
python -m benchmarks.inflection_comparison --write
python -m benchmarks.inflection_comparison --check
```

The supplied source checkout must be pristine at the pinned commit for a new
run. `--run --resume` accepts only complete records matching source/runtime/config
metadata. Default pytest does not fetch external sources; a dedicated CI job
explicitly fetches the pinned public commit and requires parity tests. Offline
result audits reconstruct committed Python source, verify the separately
fingerprinted JS adapter and lock, regenerate inputs and check trial/order/output
and timing consistency. They cannot authenticate clock readings. See
[generated runtime comparisons](inflection-comparison.md) for results and plots.

# RNIS: bounds and preliminary experiments on a recursive normalized integer index

Research note v1 — 6 December 2026. This is an exploratory repository report,
with proof arguments and archived smoke experiments. It makes no claim of
novelty, general performance superiority, or publication readiness.

Later additions are documented separately: [pinned learned-index comparisons](native-learned.md),
[seed-level measurements](learned-seeds.md), and [buffered updates](buffered-operations.md).
The v1 implementation boundaries and evidence below remain historical.

## Abstract

RNIS is a static integer multiset index that repeatedly maps a local numeric
range into buckets and recursively resolves collisions. Duplicate aggregation,
exact integer routing, and a depth-limited sorted fallback make it straightforward
to specify and test. This report establishes correctness and conservative
construction, storage, membership, and ordered-query bounds under stated cost
assumptions. A geometric key family attains the configured depth cap, showing
that numeric partitioning alone does not ensure balanced recursion.

Experiments examine monotone mapping alternatives, an ordered-query wrapper,
and a contiguous C++ implementation with native comparison baselines and SIMD
scan variants. Adaptive collision reduction often trades shallower trees for
higher construction and evaluation costs. Native measurements expose build and
memory costs alongside lookup performance; SIMD does not consistently help the
small-fallback policy. Simulated cache events reveal different instruction and
memory-access tradeoffs but do not measure physical cache behavior. The evidence
supports further controlled study. Native learned-index comparisons, hardware
counters, implemented updates, and an exhaustive priority review remain open.

## 1. Scope, questions, and implementation boundaries

The initial baseline is commit `2182789`. Subsequent hardening documents stricter
validation but preserves the mapping. This report does not modify any index
implementation. The questions are:

1. Which guarantees follow from exact monotone routing and depth fallback,
   without assuming a favorable distribution?
2. Does reducing bucket collision load improve total construction, lookup, or
   storage cost after fitting and model evaluation are included?
3. How does a contiguous native implementation compare with equivalent native
   membership implementations, and what do the SIMD and cache experiments show?
4. What can ordered-query metadata add while retaining the static tree, and
   which dynamic-operation claims remain unsupported?

| Component | Implemented behavior | Boundary |
| --- | --- | --- |
| `rnis.RNIS` | Static arbitrary-precision integer counts, membership, ordered traversal | Baseline range traversal scans intersecting nodes' bucket slots |
| `rnis.experimental.AdaptiveRNIS` | Four fixed mappings and per-node collision selection | No rank-error guarantee or workload-calibrated latency model |
| `rnis.ordered` | Pruned inclusive ranges and strict/inclusive neighbors | Additional static metadata; no updates |
| Native C++ `rnis::Index` | Contiguous int64 baseline with exact widened routing and optional small scans | Membership/counts only; no native adaptive/range/update implementation |
| Buffered updates | [Semantics and rebuild design](update-design.md) | Proposed; no implementation or performance result |

All measured tasks are membership unless explicitly described as structural
ordered-query diagnostics. Returning a count is tested, but count/range/update
throughput has not been benchmarked. Python/native timing ratios are not used
as evidence of algorithmic improvement.

## 2. Algorithm and invariants

Let `N` be the number of input records and `n` the number of distinct keys.
In archived JSON, `dataset.n` means `N` and `dataset.distinct_n` means `n`.
Aggregation produces positive multiplicities. A partition containing `m >= 2`
distinct keys chooses a bucket count `B` between 2 and the configured cap `C`.
The implementation computes:

```text
B = max(2, ceil(min(C, alpha * m)))
route(x) = min(B - 1, ((x - lo) * B) // (hi - lo))
```

`lo` and `hi` are that partition's actual minimum and maximum. The mapping uses
integer arithmetic; floating-point alpha can affect the bucket-count choice,
not the exact routing calculation once `B` is chosen. A one-key group is a leaf.
At depth limit `D`, remaining distinct keys and their counts become sorted
parallel terminal arrays. Missing child slots are explicit.

### Proposition 1: routing, termination, and count correctness

For `lo <= x <= hi`, the route is nondecreasing in `x` and lies in `[0,B-1]`.
The minimum maps to 0 and the maximum to `B-1`. Every partition therefore has
at least two populated children; each child contains fewer than `m` distinct
keys. Recursion terminates even before considering the explicit depth cap.

Proof: positive multiplication/division preserves order, as do integer flooring
and the final clamp. Substitution gives the endpoint routes. Distinct endpoints
cannot occupy the same child when `B >= 2`; any selected child omits at least one
endpoint. Induct on the decreasing distinct-key count. Leaves store their exact
aggregated multiplicity, sorted fallbacks preserve the remaining pairs, and a
query for a stored key follows exactly its construction route. External keys are
rejected at partition bounds; absent keys reaching a terminal return zero.
Traversal visits children in monotone bucket order and keys in fallback order,
so it yields exactly `sorted(Counter(values).items())`.

These statements concern successful construction with valid integer
keys/configuration, sufficient memory, and an unmodified snapshot. The low-level
exposed mapping helper does not validate its own
preconditions. Booleans are rejected by the Python public query API.

The experimental mappings inherit this argument when they are nondecreasing
and separate the endpoints. Their integer sqrt, quantized log, and rank-anchor
piecewise definitions and join arguments are given in
[adaptive mapping](adaptive-mapping.md). A quantized model may have plateaus
without violating correctness; collisions are resolved recursively or by fallback.

### Proposition 2: structural and storage budgets

For `n >= 1`, let `I` be partition nodes, `T` terminal nodes, `S = sum_v B_v`
allocated child slots, and `H` the maximum populated depth. Then:

```text
H <= min(D, n - 1)
T <= n
I <= T - 1 <= n - 1
I + T <= 2*n - 1
S <= C*I
sum_v m_v <= n*H
```

The empty tree has zero nodes/slots and reported depth zero. The depth statement
uses strict shrinkage along each path and the fallback cap. Terminal key sets
are disjoint. A rooted tree with at least two children per internal node has
`I <= T-1`. Each distinct key participates in at most `H` partitioning passes,
which gives the final sum. Permanent storage is `O(n + S)` words, excluding
input storage and variable-size key/count payloads. A fixed per-node cap gives
`S <= C*(n-1)`; it is not a bound on total allocated bytes.

More specifically, if `B_v <= kappa*m_v` for a constant `kappa`, then
`S <= kappa*n*H`. The default alpha/cap satisfies such a bound. This conditional
form avoids treating floating-point bucket-count selection as exact real
arithmetic for arbitrary parameter sizes.

### Proposition 3: construction and membership costs

Assume a word-cost model in which keys/counts fit the modeled word domain,
integer routing/comparison has constant cost, and hash-table operations have
constant expected cost. Assume linear-space counting storage and sorting cost
`O(m log(m+1))`. If `F` is the set of sorted fallbacks, construction has the
conservative bound:

```text
O(N + n + sum_v(m_v + B_v) + sum_f(m_f * log(m_f + 1)))
  <= O(N + n + n*H + S + n*log(n + 1))
```

Fallback key sets are disjoint, so their sorting terms sum to at most
`O(n log(n+1))`. On inputs requiring no fallback, that sorting term is absent.
The builder can hold temporary bucket/reference lists across the recursive
stack; a conservative peak-workspace bound is `O(n*(H+1) + S)` words in addition
to caller-owned input. Permanent representation and build peak are different.

A membership lookup costs `O(1 + H + log(m_f+1))`, with a constant terminal cost if
it reaches a leaf/empty slot instead. Thus a fixed `D` gives an `O(1 + D + log(n+1))`
worst-case lookup bound in this model, through fallback search rather than a
balanced-tree guarantee. Reported bucket steps exclude fallback comparisons.

The `O(N)` aggregation term is conditional and expected; post-aggregation
partition/sort bounds are deterministic in the word-cost model. More generally,
replace `N` in the build bound with the actual counting cost `T_count(N)`.
The hash assumption is material: neither Python integer counting nor the native
hash preprocessing provides a distribution-independent constant-time guarantee
for all adversarial keys. This report does not prove a worst-case linear counting
phase. Hash-collision stress tests are still an experimental gap.

The word-cost assumption is also material. Python keys can have arbitrary bit
length, so subtraction, multiplication, division, comparison, hashing, and
count increments need not have constant cost. A bit-aware lookup must sum actual
mapping costs over its visited nodes and comparison costs over fallback search.
The native int64 implementation uses bounded-width unsigned 128-bit intermediate
arithmetic; it rejects out-of-domain values rather than truncating them.

### Counterexample: balanced recursion does not follow

Fix any integer cap `C >= 2`, choose `R > C`, and use keys
`1, R, R**2, ..., R**(n-1)`. At a node with at least two remaining keys, every
key except the maximum has normalized position strictly below `1/R`. Since
`B <= C < R`, all those keys map to bucket zero. Only the maximum maps to the
last bucket. Each level removes just one maximum from the continuing child.

The resulting tree attains `min(D,n-1)` depth. If `n-D >= 2`, it leaves `n-D`
keys in a fallback at depth `D`. The uncapped recurrence has linear depth; the
actual implementation enforces its cap. This family uses growing-width integer
keys, so it is also a reminder that unit-cost and bit-cost analyses differ.
Regression tests use `C=4`, `R=5`, `n=40`, and several caps, including the exact
fallback size. The benchmark's dense-cluster-plus-outlier adversary is a different,
milder stress case and must not be called this worst-case family.

### Adaptive and ordered extensions

Adaptive selection evaluates four mappings and minimizes `sum_b load_b**2` in
distinct keys. Dividing by `m` gives the expected destination group size for a
uniformly chosen distinct key. It is not a workload latency objective: benchmark
hits sample input records and misses use other distributions. Selection includes
sorting for piecewise anchors and evaluation/scoring of all candidates.

A conservative word-cost adaptive construction bound is
`O(N + n + n*H*log(n+1) + S + n*log(n+1))`. Piecewise evaluation requires an
anchor bisect plus arithmetic; the segment budget is capped at 128. Fixed-policy
experiments provide controls for the additional framework costs. No global
optimality or PGM-style approximation guarantee is inferred from the selector.

The ordered wrapper stores each populated child's exact minimum/maximum and
reference. Its metadata has `I+T-1 <= 2n-2` child references for nonempty trees,
plus two bounds per reference and object/dictionary overhead: `O(n)` extra
words. Preparing it scans the existing `S` slots, costing `O(n+S)`.

A neighbor follows one child per level using minima or maxima bisection. Its
cost is the sum of `O(log(q_v+1))` over populated fanouts on the path, plus
terminal fallback search. For an inclusive range emitting `k` distinct pairs,
a conservative bound is `O(1 + k + H*log(C+1) + log(n+1))` under unit-cost comparisons.
Argument: partially intersecting nodes lie on at most two boundary paths; fully
included subtrees have branching degree at least two and can charge traversal
and `log(q_v+1) <= O(q_v)` work to their emitted terminals. Only boundary
fallbacks can pay bisection without charging that work to output. This is an
argument about these static monotone trees, not an update guarantee.

## 3. Related work and literature scope

Primary author/publisher sources were checked on 6 December 2026. Search terms
covered interpolation search, dynamic interpolation search trees, recursive
model indexes, piecewise geometric indexes, ALEX, bucket/distribution sorting,
and learned-index benchmarking. Works were included for a directly relevant
routing mechanism, correctness assumption, storage/update design, or evaluation
method. This is a scoped review, not an exhaustive systematic search or a proof
of priority. Bibliographic records are in [references.bib](references.bib).

| Prior work | Relevant established idea | Boundary of the comparison |
| --- | --- | --- |
| [Perl, Itai, and Avni, 1978](https://csaws.cs.technion.ac.il/~itai/publications/Algorithms/p550-perl.pdf) | Numeric interpolation; expected access analysis assumes uniform keys or known CDF | Does not justify RNIS expected bounds on arbitrary integers |
| [Mehlhorn and Tsakalidis, 1993](https://people.mpi-inf.mpg.de/~mehlhorn/ftp/DynamicInterpolationSearch.pdf) | Interpolation search trees with rebuilding and distributional assumptions | Different fanout/search/update structure; no IST implementation is measured here |
| [Kraska et al., 2018](https://arxiv.org/html/1712.01208v3) | Recursive model routing and position prediction followed by correction | RNIS resolves exact bucket collisions; it is not a trained RMI configuration |
| [Ferragina and Vinciguerra, 2020](https://www.vldb.org/pvldb/vol13/p1162-ferragina.pdf) | Error-controlled piecewise linear rank models and recursive segment indexing | Fixed quantile anchors provide no PGM error guarantee |
| [Ding et al., 2020](https://www.microsoft.com/en-us/research/wp-content/uploads/2020/04/MSRAlexTechnicalReportV2.pdf) | Adaptive model/layout decisions and gapped arrays for updates | Static collision minimization is not ALEX's dynamic design |
| [Devroye, 1986](https://luc.devroye.org/BucketBook.pdf), [Neubert, 1998](https://www.neubert.net/FSOIntro.html) | Bucket occupancy, numeric classification, local sorting/recursion | Generic recursive distribution-sort reference is not Flashsort or a reproduction of its layout |
| [Marcus et al., published reference format 2021](https://www.vldb.org/pvldb/vol14/p1-marcus.pdf) | Well-tuned same-language benchmarks and examination of build/cache/key-size effects | Our smoke suite is much narrower than that evaluation |

Recursive routing, numeric bucketing, learned rank approximation, and
occupancy-sensitive cost analysis all have substantial prior literature.
The appropriate current contribution is a reproducible experiment and bounded
specification of this implementation. There is insufficient evidence to claim
a new algorithmic family, better theoretical bounds, or superiority over
established learned indexes. See [detailed comparisons](related-work.md).

## 4. Experimental protocol and evidence

The generated exhibits below use only committed raw results. The audit verifies
source fingerprints against the recorded Git objects, native compiler settings,
exact native input checksums and labels, regenerated Python data/query hashes,
the real-data snapshot checksum, parsed raw Callgrind totals, and consistency
of timed hit counts, batch averages, and latency percentiles. Evidence files must
match the committed Git blobs, not merely have tracked filenames. A dirty flag alone neither proves nor disproves source identity;
these archived fingerprints match their recorded revisions. Untracked comparison
files elsewhere in the workspace are outside this audit.

Python smoke results predate the retained-allocation cleanup correction and are
kept for provenance. Their retained-byte values are not pooled with later data.
Adaptive Python and native requested-heap measurements use different allocation
protocols and are not compared as equivalent byte footprints.

The Python suite includes Python binary/interpolation traversal, generic recursive
distribution sort, and explicitly native-backed `bisect`/`set` references. The
native suite compares C++ RNIS, binary/interpolation search, scalar/SIMD scans,
and a native hash set with the same compiler flags. RNIS stores multiplicities;
sets do not, and sorted vectors retain duplicates. Native auto-vectorization is
disabled consistently to isolate explicit SIMD, not to represent every possible
production compiler configuration.

All archived sweeps use one seed and three trials. Each available workload has
100 queries. Hits sample records; in-range misses sample gaps, then an integer
within the chosen gap; external misses are generated within the supported key
domain. Dense ranges record an explicit unavailable-workload skip. Warmup precedes
primary measurement. Repeated trials reuse input/query sequences. Error bars
are observed min–max, not confidence intervals. Individual latency percentiles
include timer overhead; 100 samples do not support an extreme-tail guarantee.

<!-- BEGIN GENERATED RESULTS -->

The evidence audit covers **26 committed configurations**, **660 algorithm trials**, and **8 simulated profiles**. The real-data snapshot contains **471 records**. These are counts of archived experiments, not independent seeds or datasets.

Native timing host: **Apple M1**; compiler: **Apple clang version 16.0.0 (clang-1600.0.26.6)**. Timing/allocation tables report medians across three trials; min–max variation is retained in the data and figures. Cache rows are single-profile event totals.

### Native uniform membership: 10,000 records

| Algorithm | Build µs | Hit ns/query | Retained requested heap bytes |
| --- | ---: | ---: | ---: |
| rnis_binary | 1359.96 | 27.08 | 862456 |
| sorted_binary | 167.00 | 32.50 | 80000 |
| hash_set | 350.71 | 10.83 | 330896 |

![Native build, lookup, and requested-heap tradeoffs](figures/research/native-tradeoffs.png)

Figure 1. Same-language native comparison; seed 42, three trials, 100 hit queries per trial. Points show medians on logarithmic axes; error bars span observed trial minima/maxima, not confidence intervals. Memory excludes allocator overhead and input buffers. Sorted vectors and sets have different multiset capabilities.

### Adaptive Python mapping: 300 records

| Distribution | Variant | Build µs | Hit ns/query | Depth |
| --- | --- | ---: | ---: | ---: |
| uniform | rnis | 370.12 | 465.00 | 3 |
| uniform | rnis_adaptive | 1390.17 | 467.92 | 2 |
| exponential | rnis | 360.67 | 500.83 | 3 |
| exponential | rnis_adaptive | 1181.42 | 720.00 | 2 |
| clustered | rnis | 266.17 | 557.92 | 3 |
| clustered | rnis_adaptive | 709.67 | 749.59 | 2 |
| adversarial | rnis | 298.62 | 482.91 | 2 |
| adversarial | rnis_adaptive | 649.04 | 670.00 | 2 |
| timestamps | rnis | 411.29 | 500.83 | 4 |
| timestamps | rnis_adaptive | 1544.71 | 499.17 | 2 |

![Adaptive mapping costs and depth](figures/research/adaptive-tradeoffs.png)

Figure 2. Python baseline versus collision-selected mappings under the same seed/trial/query protocol. Build and lookup are separate panels; depth is deterministic for each input.

### Forced native fallback scan: two terminals of 16 distinct keys

| Algorithm | Hit ns/query |
| --- | ---: |
| rnis_binary | 19.59 |
| rnis_scalar_small | 27.92 |
| rnis_simd_small | 29.17 |

### Linux/GCC cache simulation: 6,000 lookups, uniform 10,000-record input

| Algorithm | Instructions | Simulated L1 data misses | Simulated branch mispredictions |
| --- | ---: | ---: | ---: |
| rnis_binary | 534251 | 11492 | 4694 |
| rnis_simd_small | 534251 | 11492 | 4694 |
| sorted_binary | 981906 | 7426 | 33494 |
| sorted_simd_scan | 273377988 | 5919721 | 6114 |
| hash_set | 144670 | 14801 | 4476 |

These profiles use an illustrative 32 KiB L1 / 8 MiB last-level model after simulated warmup. They exclude construction, parsing, serialization, and timers. They are neither physical Mac counter readings nor profiles of the Mac/Clang timing binary.

<!-- END GENERATED RESULTS -->

## 5. Interpretation and negative results

1. **Collision reduction is not latency optimization.** Adaptive trees often have
   lower depth and better occupied-slot fractions, while fitting, candidate
   scoring, and more expensive evaluation raise costs. Root-only profiling does
   not replace end-to-end lookup timing. The selector's distinct-key objective
   also differs from the evaluated hit/miss distribution.
2. **Native lookup advantage has a price.** RNIS's uniform lookup point estimate
   is below sorted binary search in this sample, while construction and requested
   heap use are higher; the hash set is faster for membership. This is a measured
   configuration, not a broad ranking. Total lifecycle cost depends on the number
   and distribution of queries and the additional operations required.
3. **SIMD is conditional and sometimes unfavorable.** The default sweep has no
   eligible small fallback arrays, so the three RNIS modes there do not measure
   a SIMD benefit. In the forced case, the scan alternatives lose to binary
   fallback. The long SIMD scan improves its scalar-scan control but remains
   much slower than binary search on that input. Keep binary as the default.
4. **Instruction count is not physical latency.** The simulated RNIS instruction
   total is lower than binary search while simulated L1 data misses are higher.
   Toolchain, layout, environment, cache model, and volatile checksum effects
   limit transfer to the Mac timing results. No physical cache-counter or GPU
   conclusion follows.
5. **Static ordered correctness is not dynamic performance.** The sparse-root
   example visits one child among 65,536 allocated slots for a point range and
   no children for an internal gap. These are deterministic visit counts, not
   timed speedups. Insertions, deletions, tombstones, rebuild peaks, and concurrent
   snapshot publication have only a design document.

The observed repeated-run variation and the wider systematic uncertainties must
both be retained. A favorable point estimate cannot remove semantic or memory
accounting differences, missing comparators, or absent distributional guarantees.

## 6. Reproduction and validation

Install the repository in a virtual environment; `requirements-dev.lock` and
`requirements-benchmark.lock` record the development environment rather than a
universal cross-platform package lock. Read [benchmark methodology](benchmarks.md)
and [native methodology](native-performance.md) before rerunning measurements.

Audit and regenerate the report without remeasuring or overwriting experiments:

```sh
python -m benchmarks.report --check
python -m benchmarks.report --write --plots
python -m pytest
ruff check .
ruff format --check .
python demo.py
python examples/ordered_queries.py
```

[`research-results.json`](research-results.json) records audited source-file hashes and numerical summaries.
The marked report tables and PNG/SVG figures are reproducible from those raw
inputs. The figure manifest checks generator/data identity and image-file hashes
without importing Matplotlib during CI checks. The audit does not require rebuilding old binaries or
accessing the network. Its Git-object checks require the historical commits;
shallow CI clones must fetch full history. Test coverage applies to the Python
modules; it is not a C++ coverage percentage or a substitute for proof review.

To create new measurements, use the sweep commands in the methodology documents.
Use a new output location or checkout when preserving this archive. New timings
need not reproduce exact values, and current source fingerprints can differ from
the old measurement revisions. Compiler flags and binary hashes identify those
differences; do not erase them to make files appear compatible.

Local validation includes Counter/bisect property oracles; native/Python count
and bucket-path parity; native seeded map oracles; huge integer and signed-int64
extrema; duplicate-heavy inputs; forced fallbacks; monotone mapping joins; and
sparse range pruning. Added bound regressions check the geometric chain,
partition shrinkage, node/slot/reference budgets, and conservative range-visit
counts. Tests corroborate examples and implementation invariants, not every
asymptotic proof step.

Linux address/undefined sanitizers passed for native core and allocation
instrumentation, and local UBSan/NEON/scalar controls passed. Apple's address
sanitizer runtime failed before startup, so it is not reported as a passing
local ASan run. The x86 path awaits execution of its native CI job; no remote CI
success is inferred from workflow files. Docker profiling records the actual
image/tool versions; the recipe does not promise future Debian package identity.

## 7. Threats to validity and open work

| Concern | Current evidence | Required next step |
| --- | --- | --- |
| Novelty/priority | Scoped primary-source review finds substantial overlap | Broader systematic review; no novelty claim meanwhile |
| Established index comparison | IST/PGM/RMI/ALEX architectural comparison | Pinned official/equivalent native implementations with validated semantics |
| Statistical generalization | One seed, three repeated trials, 100 queries/workload | Independent seeds, larger query sets, cold/warm and mixed workloads |
| Hardware behavior | Mac timings and a separate illustrative Linux simulation | Physical counters, controlled CPU placement/frequency, larger working sets |
| Hash preprocessing | Counting included in build timing | Deliberately colliding hashes and a hash-free construction control |
| Adaptive objective | Distinct-key collision proxy, fixed segment budget | Query-aware/cost-aware choices with fitting and evaluation costs included |
| Memory equivalence | Traced Python allocations and requested C++ heap payload | Consistent full/index-only accounting, allocator/RSS/peak disclosures |
| Dynamic operations | Immutable-base/delta/rebuild design | Counter state machines, failure injection, snapshot/concurrency semantics |
| Native API/domain | Static int64 membership/counts, tested ARM path | Native ordered/adaptive operations and executed x86 validation |
| GPU | Optional idea only | Representative batch demand and CPU bottleneck evidence before implementation |

A research-grade next comparison should preserve all current baselines, pin
upstream/library/compiler versions, validate absent-key and duplicate behavior,
include training/build time, and report index-only and backing-data storage
separately. Repeated independent inputs and queries should precede inferential
claims. Layout tuning should follow physical profiling rather than assuming that
fewer instructions or pointer-free storage necessarily implies lower latency.

The six-stage plan has produced a hardened baseline, experiment infrastructure,
experimental mappings, ordered queries, a dynamic design, native CPU work, and
this report. The table above records incomplete empirical and theoretical work;
completion of this document is not evidence that those questions are settled.
No license is selected and no publication or remote issue creation is performed.

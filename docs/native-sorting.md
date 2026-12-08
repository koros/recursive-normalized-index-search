# Native RNIS sorting study

Host: Apple M1. Recorded revision: `31c35f66a14d9c02ac55156c22b985c18fef6506`. 540 timed algorithm trials, with separate allocation passes.

All algorithms sort the same 16-byte records (signed int64 key, uint64 original identity), return a fresh vector, and include output copying and scratch allocation in timed work. Input parsing, oracle construction, validation and process startup are excluded. One in-process warmup precedes each measurement. Three seeds, five trials per seed, randomized algorithm order; cells are medians of seed medians. JSON retains observed ranges. Duplicate-heavy inputs have ten-key support; adversarial64 is a dense range plus INT64_MAX (seeds permute the same multiset).

RNIS uses exact integer histogram/prefix/scatter routing, alpha=1, depth=32, small-partition threshold=32, maximum 65,536 buckets, cumulative one-million-slot budget. Pure mode raises on guards. Hybrid uses std::stable_sort locally, which differs from Python's Timsort fallback. Completed routing counters are checked against Python flat RNIS by property tests. Eight-pass 8-bit LSD radix and bottom-up merge are local reference implementations; std::stable_sort and std::sort are production references. std::sort does not promise stable ties and is labeled separately.

Requested-allocation peaks include output and temporary buffers, exclude existing inputs/oracles, allocator headers and RSS, and come from a separate instrumented binary. All records are ordinarily aligned; no over-aligned allocation is used. Timings use steady_clock with instrumentation disabled. Native build records compiler, flags, source hashes and binary hashes; auto-vectorization is disabled consistently by the shared native build policy. No SIMD-specific sorting is implemented.

![Native sort times](figures/native-sort/time.png)

![Native allocation peaks](figures/native-sort/memory.png)

| Input | n | RNIS pure ms | RNIS hybrid ms | Merge ms | Radix ms | std::stable_sort ms | std::sort ms (unstable) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| uniform | 10000 | 0.362 | 0.192 | 0.522 | 0.280 | 0.476 | 0.471 |
| uniform | 100000 | 4.376 | 2.109 | 6.659 | 2.527 | 7.063 | 5.830 |
| duplicates | 10000 | 0.126 | 0.130 | 0.301 | 0.322 | 0.263 | 0.136 |
| duplicates | 100000 | 1.201 | 1.216 | 3.272 | 3.182 | 4.019 | 1.362 |
| adversarial64 | 10000 | 0.169 | 0.168 | 0.522 | 0.287 | 0.478 | 0.456 |
| adversarial64 | 100000 | 4.034 | 2.360 | 6.701 | 2.997 | 7.107 | 5.835 |

## Allocation peaks

| Input | n | RNIS pure KiB | RNIS hybrid KiB | Merge KiB | Radix KiB | std::stable_sort KiB | std::sort KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| uniform | 10000 | 534.6 | 534.6 | 312.5 | 312.5 | 312.5 | 156.2 |
| uniform | 100000 | 4789.0 | 4789.0 | 3125.0 | 3125.0 | 3125.0 | 1562.5 |
| duplicates | 10000 | 391.2 | 391.2 | 312.5 | 312.5 | 312.5 | 156.2 |
| duplicates | 100000 | 3637.6 | 3637.6 | 3125.0 | 3125.0 | 3125.0 | 1562.5 |
| adversarial64 | 10000 | 390.6 | 390.6 | 312.5 | 312.5 | 312.5 | 156.2 |
| adversarial64 | 100000 | 5941.0 | 5941.0 | 3125.0 | 3125.0 | 3125.0 | 1562.5 |

## Observed tradeoff

Hybrid RNIS speedup versus `merge` ranges from 2.31 to 3.16 across the six groups (ratios of reported median times).

Hybrid RNIS speedup versus `radix` ranges from 1.20 to 2.62 across the six groups (ratios of reported median times).

Hybrid RNIS speedup versus `std_stable_sort` ranges from 2.02 to 3.35 across the six groups (ratios of reported median times).

Hybrid RNIS speedup versus `std_sort` ranges from 1.04 to 2.76 across the six groups (ratios of reported median times).

Hybrid RNIS used 1.16–1.90 times the requested-allocation peak of merge/radix in these cases. Its histogram, pending-region stack and scatter storage have a measurable cost. Native duplicate-heavy results differ from the Python layout experiment; language, record representation and fallback implementation differ, so those cohorts do not isolate a cause.

The separate Linux cache simulation has mixed results: RNIS does not minimize every instruction or cache-miss counter. It cannot explain the macOS timing wins by itself. Larger sizes, ordered inputs, wider payloads, other compilers and machines remain necessary before making broader performance claims.

## Reproduction and limits

```sh
python -m benchmarks.native_sort --run
python -m benchmarks.native_sort --write
python -m benchmarks.native_sort --check
```

The run refuses nonempty destinations and saves failed/timeout cases before auditing. Offline checks regenerate inputs and summaries and verify sources at the recorded commit; they cannot authenticate clock readings. This single-machine, bounded-size experiment does not establish general superiority or novelty. Keys outside int64 require the Python API. Stable record correctness is verified against std::stable_sort and Python oracles; no general key callback or insertion fallback is exposed. See [native API](native-sorting-api.md) and [cache simulation](native-sorting-cache.md).

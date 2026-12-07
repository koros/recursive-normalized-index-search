# RNIS versus eight sorting references

The ten entries include RNIS baseline and hybrid as separate implementations: RNIS baseline, RNIS hybrid, quick, merge, heap, insertion, dense counting, signed-offset radix, recursive bucket, and production built-in sorted. Thus there are eight external reference algorithms plus the two RNIS variants.

Host: Apple M1; CPython 3.13.9. Source `9d83357f3a386d60e9fb9dada2863fb9af9a41d5`. Seed 42; three trials, one warmup; sizes 1,000 and 10,000; uniform, duplicate-heavy and dense-plus-outlier data; random, ascending, descending and nearly sorted order. All successful outputs match sorted() and preserve the input. Configuration order and per-trial algorithm order are deterministically randomized.

There are 660 valid timed trials and 60 skipped/timeout trials across 24 configurations. Timing, common input copying, traced memory and RNIS diagnostics are separate. The previous seven-entry [sorting cohort](sorting-results.md) is preserved and not pooled with this study.

![Random-order sorting times](figures/sorting-comparison/time.png)

![Random-order traced peak memory](figures/sorting-comparison/memory.png)

Bars show three-trial medians and observed min–max ranges; they are not confidence intervals. Missing combinations have no bars. RNIS is blue, other educational Python references are green, production built-in sorted is black. Native-backed built-in sorted is a production reference, not an isolated same-language algorithm comparison.

## Random input: 10,000 records

All times are milliseconds; memory is peak traced Python allocations, excluding existing input, allocator overhead and RSS. The ratio is comparator time / RNIS hybrid time, paired within each trial: greater than one favors RNIS, less than one favors the comparator.

| Distribution | Sort | Median ms | Peak traced KiB | Time / RNIS hybrid | Valid / unavailable |
| --- | --- | ---: | ---: | ---: | ---: |
| adversarial | Recursive bucket | 5.666 | 1743.9 | 0.474 | 3 / 0 |
| adversarial | Counting | skipped | — | — | 0 / 3 |
| adversarial | Heap | 20.997 | 78.6 | 1.693 | 3 / 0 |
| adversarial | Insertion | skipped | — | — | 0 / 3 |
| adversarial | Merge | 14.443 | 239.9 | 1.153 | 3 / 0 |
| adversarial | Quick | 8.294 | 159.4 | 0.677 | 3 / 0 |
| adversarial | Radix | 18.297 | 879.1 | 1.529 | 3 / 0 |
| adversarial | RNIS baseline | 12.428 | 2203.6 | 1.011 | 3 / 0 |
| adversarial | RNIS hybrid | 12.403 | 2203.6 | 1.000 | 3 / 0 |
| adversarial | Built-in sorted | 1.420 | 117.3 | 0.119 | 3 / 0 |
| duplicates | Recursive bucket | 2.919 | 810.0 | 0.824 | 3 / 0 |
| duplicates | Counting | 0.524 | 87.7 | 0.153 | 3 / 0 |
| duplicates | Heap | 23.056 | 78.6 | 6.510 | 3 / 0 |
| duplicates | Insertion | skipped | — | — | 0 / 3 |
| duplicates | Merge | 13.271 | 241.1 | 3.728 | 3 / 0 |
| duplicates | Quick | 1.669 | 160.2 | 0.473 | 3 / 0 |
| duplicates | Radix | 0.862 | 266.6 | 0.246 | 3 / 0 |
| duplicates | RNIS baseline | 4.074 | 1345.5 | 1.150 | 3 / 0 |
| duplicates | RNIS hybrid | 3.542 | 1345.5 | 1.000 | 3 / 0 |
| duplicates | Built-in sorted | 0.567 | 113.5 | 0.160 | 3 / 0 |
| uniform | Recursive bucket | 6.726 | 917.0 | 0.654 | 3 / 0 |
| uniform | Counting | 7.728 | 1161.0 | 0.747 | 3 / 0 |
| uniform | Heap | 20.218 | 78.6 | 2.037 | 3 / 0 |
| uniform | Insertion | skipped | — | — | 0 / 3 |
| uniform | Merge | 14.621 | 239.9 | 1.423 | 3 / 0 |
| uniform | Quick | 8.580 | 162.2 | 0.835 | 3 / 0 |
| uniform | Radix | 2.211 | 890.9 | 0.227 | 3 / 0 |
| uniform | RNIS baseline | 13.687 | 1856.2 | 1.316 | 3 / 0 |
| uniform | RNIS hybrid | 10.276 | 1856.2 | 1.000 | 3 / 0 |
| uniform | Built-in sorted | 0.879 | 117.3 | 0.089 | 3 / 0 |

## Input order sensitivity: 10,000 records

| Distribution | Order | RNIS hybrid ms | Built-in sorted ms |
| --- | --- | ---: | ---: |
| uniform | random | 10.276 | 0.879 |
| uniform | ascending | 8.345 | 0.042 |
| uniform | descending | 8.711 | 0.051 |
| uniform | nearly_sorted | 11.351 | 0.366 |
| duplicates | random | 3.542 | 0.567 |
| duplicates | ascending | 4.313 | 0.031 |
| duplicates | descending | 3.347 | 0.060 |
| duplicates | nearly_sorted | 3.550 | 0.275 |
| adversarial | random | 12.403 | 1.420 |
| adversarial | ascending | 12.278 | 0.081 |
| adversarial | descending | 11.458 | 0.087 |
| adversarial | nearly_sorted | 11.536 | 0.548 |

## Observed tradeoffs

For random uniform data at 10,000 records, RNIS hybrid took 10.276 ms, compared with 2.211 for radix, 6.726 for recursive bucket and 0.879 for built-in sorted. Its traced peak was 1856.2 KiB versus 78.6 for heap. Time and memory favor different implementations.

On duplicate-heavy random data, dense counting took 0.524 ms versus 3.542 for RNIS hybrid. On the huge-outlier random data, RNIS hybrid took 12.403 ms versus 18.297 for radix; dense counting was skipped. These observations reflect declared implementations and resource limits, not a universal ordering of sorting algorithms.

## Skips and interpretation

Insertion sort is limited to n <= 2,000 to avoid impractical quadratic work. Dense counting is limited to min(1,000,000, max(256, 32*n)) count-array entries: the huge-outlier case is intentionally skipped. Radix is limited to 64 byte passes and educational quicksort to 20,000 records. Resource skips are not evidence that an algorithm is mathematically incapable of sorting that input.

All interfaces return a fresh list. Heap and insertion internally mutate their private copy. These references accept integers only; record stability is tested for RNIS but is not measured for the other references. Dense counting is range-sensitive, radix is key-width-sensitive, and the fixed 100-digit outlier deliberately stresses these differences. Only one seed and one machine are used; finite measurements do not establish asymptotic complexity or universal superiority.

Reproduce: `python -m benchmarks.sorting_comparison --run --directory /tmp/rnis-comparison`. Resume with `--run --resume` at the same destination and unchanged source/environment. `--write` regenerates the default archived report/CSV/figures; `--check` audits it without matplotlib or external data downloads.

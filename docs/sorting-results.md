# Initial RNIS-Sort measurements

Host: Apple M1; Python 3.13.9 (CPython). Source: `fbdc7eb6e55026ff1c910d0783dc5f22995dcef4`. Six distributions, sizes 100 and 1,000, seed 42, three trials and one warmup per sort. These are small integration measurements, not publication-quality evidence or independent seeds.

Track A contains educational Python RNIS baseline/hybrid, three-way quicksort, bottom-up merge sort, signed-offset LSD radix and the pre-existing generic recursive bucket sort. Track B is Python's production built-in `sorted()`. Python-versus-native execution does not isolate algorithmic efficiency. No Flashsort, Proxmap, learned-sort, flat or GPU implementation is claimed.

Copies are separately timed; key validation/decorating and algorithm-internal allocations remain inside sort time. Correctness checks and data generation are untimed. Each subprocess separately measures tracemalloc memory and instrumented RNIS execution. Traced Python allocations exclude pre-existing input and allocator overhead; these are not RSS. Unknown comparison/allocation/cache counts are null. Timeouts/guards are absent from rankings, never zero.

![Sorting execution time](figures/sorting/time.png)

![Linear sorting time](figures/sorting/time-linear.png)

![Sorting throughput](figures/sorting/throughput.png)

![Speedup relative to built-in sorted](figures/sorting/speedup.png)

Speedup is built-in sorted time divided by algorithm time, paired within each trial; values above one favor the algorithm. The production/native implementation difference remains a confound, not an isolated algorithm comparison.

![Traced peak memory](figures/sorting/memory.png)

Figures show trial medians with observed min–max, not confidence intervals. Every output matched `sorted()` outside timing and input mutation was checked. All implementations return a new list; RNIS stable record semantics are tested separately. The integer-only reference APIs do not establish record stability.

| Distribution | Algorithm | Track | n | Median ms | Peak traced bytes | Valid / unavailable trials |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| adversarial | rnis_baseline | educational Python | 1000 | 1.1563 | 227316 | 3 / 0 |
| adversarial | rnis_hybrid | educational Python | 1000 | 1.1630 | 227316 | 3 / 0 |
| adversarial | quick_python | educational Python | 1000 | 0.6520 | 16864 | 3 / 0 |
| adversarial | merge_python | educational Python | 1000 | 1.1198 | 26104 | 3 / 0 |
| adversarial | radix_python | educational Python | 1000 | 2.3101 | 95220 | 3 / 0 |
| adversarial | bucket_python | educational Python | 1000 | 0.5662 | 184464 | 3 / 0 |
| adversarial | sorted_builtin | production | 1000 | 0.0947 | 12072 | 3 / 0 |
| clustered | rnis_baseline | educational Python | 1000 | 0.8356 | 138948 | 3 / 0 |
| clustered | rnis_hybrid | educational Python | 1000 | 0.7395 | 138948 | 3 / 0 |
| clustered | quick_python | educational Python | 1000 | 0.4518 | 16704 | 3 / 0 |
| clustered | merge_python | educational Python | 1000 | 1.0683 | 26104 | 3 / 0 |
| clustered | radix_python | educational Python | 1000 | 0.2562 | 80000 | 3 / 0 |
| clustered | bucket_python | educational Python | 1000 | 0.6038 | 125616 | 3 / 0 |
| clustered | sorted_builtin | production | 1000 | 0.0567 | 12088 | 3 / 0 |
| duplicates | rnis_baseline | educational Python | 1000 | 0.4138 | 139716 | 3 / 0 |
| duplicates | rnis_hybrid | educational Python | 1000 | 0.8065 | 139716 | 3 / 0 |
| duplicates | quick_python | educational Python | 1000 | 0.1842 | 16832 | 3 / 0 |
| duplicates | merge_python | educational Python | 1000 | 1.2229 | 26608 | 3 / 0 |
| duplicates | radix_python | educational Python | 1000 | 0.1317 | 42960 | 3 / 0 |
| duplicates | bucket_python | educational Python | 1000 | 0.3011 | 88060 | 3 / 0 |
| duplicates | sorted_builtin | production | 1000 | 0.0615 | 11736 | 3 / 0 |
| exponential | rnis_baseline | educational Python | 1000 | 1.2856 | 164804 | 3 / 0 |
| exponential | rnis_hybrid | educational Python | 1000 | 0.6644 | 164804 | 3 / 0 |
| exponential | quick_python | educational Python | 1000 | 0.6347 | 16736 | 3 / 0 |
| exponential | merge_python | educational Python | 1000 | 1.1460 | 26104 | 3 / 0 |
| exponential | radix_python | educational Python | 1000 | 0.2122 | 98304 | 3 / 0 |
| exponential | bucket_python | educational Python | 1000 | 0.6738 | 92460 | 3 / 0 |
| exponential | sorted_builtin | production | 1000 | 0.0698 | 12072 | 3 / 0 |
| gaussian | rnis_baseline | educational Python | 1000 | 0.6576 | 169004 | 3 / 0 |
| gaussian | rnis_hybrid | educational Python | 1000 | 0.7151 | 169004 | 3 / 0 |
| gaussian | quick_python | educational Python | 1000 | 0.5724 | 16976 | 3 / 0 |
| gaussian | merge_python | educational Python | 1000 | 1.1445 | 26120 | 3 / 0 |
| gaussian | radix_python | educational Python | 1000 | 0.2310 | 85920 | 3 / 0 |
| gaussian | bucket_python | educational Python | 1000 | 0.3548 | 92732 | 3 / 0 |
| gaussian | sorted_builtin | production | 1000 | 0.0663 | 12096 | 3 / 0 |
| uniform | rnis_baseline | educational Python | 1000 | 1.5135 | 192900 | 3 / 0 |
| uniform | rnis_hybrid | educational Python | 1000 | 0.9199 | 192900 | 3 / 0 |
| uniform | quick_python | educational Python | 1000 | 0.7113 | 16768 | 3 / 0 |
| uniform | merge_python | educational Python | 1000 | 1.1211 | 26104 | 3 / 0 |
| uniform | radix_python | educational Python | 1000 | 0.2072 | 110304 | 3 / 0 |
| uniform | bucket_python | educational Python | 1000 | 0.5800 | 100228 | 3 / 0 |
| uniform | sorted_builtin | production | 1000 | 0.0709 | 12096 | 3 / 0 |

## Observations

The RNIS hybrid had a slower median than production built-in sorted in 12 of 12 configurations. This negative result includes interpreter and API-contract costs. The allocating generic bucket comparator is also retained because the algorithms overlap; the RNIS name does not imply an advantage over that reference. Timing variation is visible in the raw trials and error bars; one seed and three repetitions do not establish statistical significance.

![Theoretical reference functions](figures/sorting/theory.png)

Theoretical curves are dimensionless growth functions normalized at n=4, not milliseconds, measured operation counts or claims about RNIS complexity. Finite timing curves do not prove asymptotic bounds.

## Limits and reproduction

The allocating RNIS baseline is a stable recursive distribution/bucket sort with explicit guards. Hybrid uses built-in stable sorting locally by default. Its behavior therefore overlaps the bucket-sort reference and its fallback; the name does not establish novelty. A pure baseline guard produces a skip, whereas hybrid falls back. Allocation factor, input order, native tuning, more distributions, independent seeds and larger-scale studies remain future work in the Phase II roadmap.

```sh
python -m benchmarks.sorting_sweep --output-dir /tmp/rnis-sorting
python -m benchmarks.sorting_report --write
python -m benchmarks.sorting_report --check
```

`--resume` on the sweep reuses complete files only when configuration, source fingerprint and environment match. Hard process-memory limits are not implemented; the API bounds input count and cumulative bucket headers, and workers have timeouts. See [sorting API and bounds](sorting.md) and [Phase II assessment](phase2-assessment.md). The source audit verifies committed source bytes and regenerated inputs; it cannot authenticate physical clock readings.

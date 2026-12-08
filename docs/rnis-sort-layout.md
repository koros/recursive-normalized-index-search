# RNIS-Sort profiling and flat-buffer experiment

The unchanged baseline was profiled first at `a9ddeba8bec28109d32c0b6f4bcc51c4ddc6aed8`. For 10,000 uniform records, hybrid construction produced 151,748 instrumented calls and 6,314 terminal partitions. Source-filtered snapshots attributed about 645,120 bytes to the largest decoration allocation site and 645,176 bytes to the largest bucket-header site. These are sampled live allocations, not whole-process RSS. cProfile/line-trace overhead is excluded from benchmark timings.

The opt-in `rnis_sort_flat` replaces per-record tuples and nested bucket lists with contiguous Python reference vectors, a histogram reused as prefix cursors/bucket ends, and reusable scatter buffers. Integer keys alias the record vector; keyed records use a separate key vector and one key extraction per input. Singleton regions need no queued task or min/max generators. This is not a packed native numeric layout or an inferred hardware-cache result.

Exact routing, ascending bucket order, stable ties, configuration validation and successful terminal/fallback diagnostics match the original. Histogram and scatter evaluate each partition index twice; the recorded index-calculation metric is therefore doubled. The baseline implementation, baseline mapping and default CLI remain unchanged. This bundles storage, singleton handling and direct integer fallback changes; it does not isolate their individual effects. Partial diagnostics on a guarded failure may differ because flat singletons are finalized during scatter.

Timing host: Apple M1; Python 3.13.9 (CPython). Measurement source `6d6fee9deeedf001988a2a3f319106b4fb7fbcc4`. Three random seeds (7, 19, 43), three trials per seed, one warmup; random ordering; uniform, duplicate-heavy and dense-plus-outlier inputs; 10,000 and 100,000 records. There are 270 validated algorithm trials across 18 configurations.

Each seed first receives a median across its trials. Tables/plots report the median and observed min–max of the three seed medians, giving seeds equal weight. Speedups and peak-memory ratios pair matching baseline/flat trials before summarizing within and across seeds. Uniform seeds change the sampled multiset; duplicate-heavy seeds change counts over the same ten-key support; outlier seeds change permutation of one fixed multiset. Ranges are not confidence intervals; they mix seed sensitivity and timing noise. Copy time, ordinary tracemalloc memory and instrumented metrics use separate passes. Existing input and allocator overhead are excluded from traced memory.

![Sort times](figures/rnis-sort-layout/time.png)

![Peak traced allocations](figures/rnis-sort-layout/memory.png)

## Hybrid results

Time is ms; peak is KiB. Speedup >1 favors flat. Peak ratio is baseline/flat (>1 means flat used less traced peak memory). Ranges across seed medians are retained in the JSON/CSV and plotted.

| Distribution | n | Bucket hybrid ms | Flat hybrid ms | Speedup | Bucket peak KiB | Flat peak KiB | Peak ratio |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| uniform | 10000 | 9.049 | 5.966 | 1.47 | 1855.6 | 809.5 | 2.29 |
| uniform | 100000 | 99.460 | 63.124 | 1.48 | 15266.6 | 6990.8 | 2.18 |
| duplicates | 10000 | 3.390 | 4.205 | 0.80 | 1345.4 | 787.1 | 1.71 |
| duplicates | 100000 | 33.704 | 39.119 | 0.86 | 11216.9 | 6468.0 | 1.73 |
| adversarial | 10000 | 11.846 | 7.229 | 1.66 | 2203.6 | 787.1 | 2.80 |
| adversarial | 100000 | 127.392 | 97.767 | 1.30 | 16567.4 | 7324.9 | 2.26 |

## Limits and next questions

Flat remains an explicit experimental layout, not a replacement default. The study covers integer sorting, not keyed-record performance, multiple machines or native packed arrays. Stable keyed records and huge integers have oracle tests, but that is not evidence of equivalent performance. Two mapping passes can penalize expensive arithmetic. The insertion fallback remains potentially quadratic. Logical bucket/item limits are not byte limits; Python integers and record/key objects have additional storage and bit-operation costs.

Pure baseline, pure flat and production built-in sorted measurements are retained alongside hybrid in the raw data and CSV. A Python layout improvement does not establish superiority over optimized standard libraries or prove asymptotic complexity. Profiles and timing studies are distinct cohorts. The source audit verifies the unchanged baseline bytes, input regeneration, raw timing consistency and flat/baseline metric parity; it cannot authenticate clock readings.

```sh
python -m benchmarks.rnis_sort_profile --output-dir /tmp/rnis-profile
python -m benchmarks.rnis_sort_layout --run --directory /tmp/rnis-layout
python -m benchmarks.rnis_sort_layout --write
python -m benchmarks.rnis_sort_layout --check
```

Use `--run --resume` only with unchanged source/configuration/environment. Failed or incomplete cases are retained and rejected rather than ranked. See [flat API and memory model](sorting-flat.md).

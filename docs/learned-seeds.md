# Seed-level native learned-index study

This separate cohort contains **18 configurations** and **324 timed algorithm trials**, plus the same number of separate allocation runs. Seeds: 7, 19, 43; sizes: 10000, 100000. Each configuration has 3 trials, one warmup and 300 queries per available workload.

Host: Apple M1; compiler: Apple clang version 16.0.0 (clang-1600.0.26.6). The [bounded multiset protocol](native-learned.md), adapters and comparator settings are unchanged. This cohort is kept separate from the earlier seed-42 measurements.

Trials reuse a seed's input and query sets. We take the median across trials within each seed, then report the median and observed min–max across those seed medians. Seeds receive equal weight. Error bars are descriptive ranges, not confidence intervals. Per-query p95 summaries in the JSON are medians of trial p95 values, not pooled latency percentiles.

Uniform seeds generate different sampled multisets. Clustered seeds change counts over the same possible 200-key support. Outlier52 seeds change input permutation and queries over the same fixed dense-plus-outlier multiset; these are not independent data distributions. All measurements share one machine and build configuration.

![Uniform seed-level comparison](figures/learned-seeds/uniform.png)

## Results at 100,000 input records

Each cell is median [minimum, maximum] across seed medians. Build includes aggregation/sorting; lookup is hit batch ns/query; heap is retained requested payload bytes and excludes allocator overhead.

| Distribution | Comparator | Build µs | Hit ns/query | Retained bytes |
| --- | --- | ---: | ---: | ---: |
| clustered | alex_portable | 1125.29 [1073.21, 1362.17] | 7.36 [7.08, 7.36] | 5160 [5160, 5160] |
| clustered | hash_counts | 1119.54 [1060.42, 1193.25] | 8.89 [8.33, 9.03] | 9576 [9576, 9576] |
| clustered | pgm16_adapted | 1123.04 [1112.75, 1133.67] | 26.81 [26.81, 27.08] | 3360 [3360, 3360] |
| clustered | pgm64_adapted | 1106.29 [1080.00, 1430.42] | 19.72 [19.17, 19.86] | 3248 [3248, 3248] |
| clustered | rnis_counts | 1129.04 [1107.25, 1186.25] | 17.36 [16.67, 17.78] | 13888 [13888, 13888] |
| clustered | sorted_counts | 1118.17 [1110.71, 1131.12] | 14.58 [14.45, 15.00] | 3200 [3200, 3200] |
| outlier52 | alex_portable | 10202.04 [10166.42, 25344.00] | 5.28 [5.28, 6.11] | 2303856 [2303856, 2303856] |
| outlier52 | hash_counts | 3195.88 [3054.25, 4333.92] | 3.19 [3.05, 4.03] | 4023016 [4023016, 4023016] |
| outlier52 | pgm16_adapted | 11562.96 [11433.79, 13018.12] | 25.00 [24.03, 25.70] | 1606272 [1606272, 1606272] |
| outlier52 | pgm64_adapted | 11489.75 [11370.54, 14169.42] | 27.08 [26.95, 27.08] | 1600416 [1600416, 1600416] |
| outlier52 | rnis_counts | 16465.62 [15523.38, 16498.50] | 36.11 [34.17, 36.81] | 13631488 [13631488, 13631488] |
| outlier52 | sorted_counts | 9415.83 [9412.58, 16514.92] | 48.47 [46.25, 90.14] | 1600000 [1600000, 1600000] |
| uniform | alex_portable | 12556.29 [12182.75, 13674.04] | 16.39 [15.83, 18.20] | 2192480 [2190944, 2194312] |
| uniform | hash_counts | 4468.46 [4035.67, 5422.04] | 11.53 [10.97, 12.50] | 3868296 [3866184, 3870856] |
| uniform | pgm16_adapted | 12904.04 [11940.21, 13111.00] | 30.28 [30.14, 32.36] | 1528608 [1527552, 1529904] |
| uniform | pgm64_adapted | 12097.83 [11488.29, 12381.54] | 32.78 [31.94, 35.55] | 1523040 [1521984, 1524320] |
| uniform | rnis_counts | 18192.21 [17444.38, 18774.92] | 37.36 [35.97, 40.14] | 13631488 [13631488, 13631488] |
| uniform | sorted_counts | 10889.38 [10629.79, 11326.25] | 51.11 [49.31, 52.22] | 1522640 [1521584, 1523920] |

## Observed tradeoffs

At 100,000 uniform input records, RNIS's median hit time across seed medians was 37.36 ns/query, compared with 11.53 for hash counts. Its build cost was 18192.21 versus 4468.46 µs, and retained heap was 13631488 versus 3868296 bytes. This measured configuration did not improve on the hash-count reference in those three metrics. The table records other comparators' time/memory tradeoffs without ranking their best tuned implementations.

Recorded measurement source: `9a12473b40c1578c79173e10c0956af7b4ef0ca5`. Configuration order was randomized, but CPU placement, frequency and operating-system activity were not controlled. Differences across seeds mix input/query changes with timing noise; three seed values do not establish statistical significance.

## Interpretation limits

These measurements test sensitivity to seeds and scale under a declared protocol, not novelty or universal superiority. Out-of-range misses mostly exercise the common bounds guard. Raw inputs, per-query samples, trial order and metadata remain archived; skipped workloads remain absent rather than becoming zero timings. RMI, interpolation search trees, broader tuning, additional real datasets and hardware-counter profiling remain open.

## Reproduce and audit

```sh
python -m benchmarks.learned_build --fetch --test
python -m benchmarks.learned_study --run --directory /tmp/rnis-learned-seeds
python -m benchmarks.learned_study --audit --directory /tmp/rnis-learned-seeds
python -m benchmarks.learned_study --write
python -m benchmarks.learned_study --check
```

`--run` refuses to overwrite an existing directory. It uses the recorded, fixed randomized configuration order. `--write` audits the default archived study and regenerates this report, JSON summary and figure manifest. `--check` verifies the full study, summary, report, generator and exported figure hashes without external header downloads. A fresh run has new timings; select its directory explicitly when auditing it. Source and consistency audits cannot authenticate physical clock readings.

# Initial native learned-index results

This separate bounded multiset cohort archives **10 configurations**, **180 timed algorithm trials**, and **180 separate allocation runs**. Seed 42, three trials, one warmup, and 100 queries per available workload were used. The [protocol](native-learned.md) documents pins, settings, repairs and limitations. Baseline RNIS mapping is unchanged.

Timing host: Apple M1; Apple Clang 16.0.0; one thread. Native comparators share scalar compiler flags. These are small, single-seed smoke measurements, not confidence intervals or evidence of general superiority. Raw inputs, individual latency samples, query order and metadata are in `benchmarks/results/learned`.

## Uniform: 10,000 input records

Medians across three trials; build includes duplicate aggregation and sorting where required. Hit time is batch nanoseconds per query. Heap is requested retained allocation payload, excluding allocator overhead and input buffers.

| Comparator | Build µs | Hit ns/query | Retained bytes |
| --- | ---: | ---: | ---: |
| rnis_counts | 1646.83 | 32.50 | 862456 |
| pgm16_adapted | 1080.12 | 32.09 | 152672 |
| pgm64_adapted | 1085.83 | 27.91 | 152208 |
| alex_portable | 1099.88 | 17.50 | 219184 |
| sorted_counts | 954.58 | 31.66 | 152048 |
| hash_counts | 392.92 | 10.42 | 406920 |

![Build times](figures/learned/uniform-build_ms.png)

![Hit lookup times](figures/learned/uniform-hits_batch_ns.png)

![Retained heap](figures/learned/uniform-retained_bytes.png)

Error bars show observed trial minima and maxima. The [figure manifest](figures/learned/manifest.json) records the plotting command and hashes of the generator, raw evidence and exported figures.

## Findings and limits

RNIS did not improve on the hash-count reference in this uniform run: it took longer to build and lookup and retained more heap. Adapted PGM used less retained heap than RNIS; the portable ALEX variant had faster hit lookup here. This comparison reflects the declared adapters and settings. It does not rank their best tuned implementations.

The timestamp case also exposes a tradeoff: at 471 input records, portable ALEX had a median build cost of 2,098.79 µs versus RNIS’s 112.12 µs, despite faster hit lookup (11.25 versus 30.42 ns/query). Broader tuning, independent seeds and larger workloads are needed before drawing general conclusions. Duplicate-heavy dense datasets can have no in-range misses; those workloads are explicitly skipped, never counted as zero-latency measurements. Out-of-range timings mainly measure the common bounds guard.

## Validate or regenerate figures

```sh
python -m benchmarks.learned_audit benchmarks/results/learned/*.json
python -m pytest --no-cov tests/test_learned_evidence.py
python -m benchmarks.plot benchmarks/results/learned/uniform-1000.json \
  benchmarks/results/learned/uniform-10000.json --output-dir docs/figures/learned \
  --metrics build_ms hits_batch_ns retained_bytes
```

The source audit checks the recorded Git revision, pins, patches, exact inputs, regenerated workload labels and timing/percentile consistency. It cannot authenticate physical clock readings. Rebuilding external sources requires the explicit pinned fetch described in the protocol. Recording metadata truthfully marks the tree dirty because user-owned untracked result files were present; the audit verifies benchmark and native source bytes against the recorded commit.

The [v1 research report](research-report.md) remains a historical evidence cohort. RMI, interpolation search trees, more extensive tuning, hardware counters and larger independent-seed studies remain open.

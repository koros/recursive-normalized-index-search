# Native experiment archive

This archive preserves a small validation sweep, not a publication-quality
performance study. No general superiority or novelty is claimed.

Source revision: `a0f84747fc4f8a38549272dba7c5a1175f1c2a1d`.
Timing host: Apple M1; macOS-26.6.2-arm64-arm-64bit-Mach-O.
The JSON records exact compiler/version/flags, binary/source hashes, hardware,
seed/configuration, randomized execution order, raw latency samples, and memory.
Dirty flags reflect generated/untracked results; benchmark sources were committed.

Eight default configurations cover uniform, duplicate-heavy, adversarial64, and
real timestamp data. Two separate configurations force small fallbacks. Each
uses three trials, one warmup, seed 42, and 100 queries per available workload.
Each JSON has a checksum-verified companion input with every value/query.
Raw input/profiler whitespace is preserved verbatim; scoped Git attributes
exclude only those generated file types from whitespace lint.

## Native timing observations

Medians across three trials. Batch lookup includes only membership and checksum
accumulation, excluding process startup/parsing/build. Requested heap bytes
exclude allocator metadata, fragmentation, stack, input buffers, and process RSS.

| Uniform, 10,000 records | Build µs | Hit ns/query | Retained requested bytes |
| --- | ---: | ---: | ---: |
| rnis_binary | 1359.96 | 27.08 | 862456 |
| rnis_scalar_small | 1506.92 | 27.92 | 862456 |
| rnis_simd_small | 1411.67 | 30.00 | 862456 |
| sorted_binary | 167.00 | 32.50 | 80000 |
| sorted_interpolation | 174.46 | 54.59 | 80000 |
| sorted_scalar_scan | 173.67 | 1580.41 | 80000 |
| sorted_simd_scan | 166.12 | 1150.83 | 80000 |
| hash_set | 350.71 | 10.83 | 330896 |

Default runs contain no small fallback arrays: differences among their three
RNIS modes are not evidence of a SIMD benefit. Uniform RNIS lookup was faster
than sorted binary search in this sample, but its construction and requested
heap costs were substantially higher, and the hash set lookup was faster.
Different supported representations and this single-seed/tiny-query sweep
prevent a broad algorithmic ranking. Inspect raw variation and other datasets.

| Forced two 16-key fallbacks, 32 records | Hit ns/query |
| --- | ---: |
| rnis_binary | 19.59 |
| rnis_scalar_small | 27.92 |
| rnis_simd_small | 29.17 |

The explicit SIMD fallback scan did not improve this small-fallback workload.
SIMD improved the longer whole-array scan in the 10,000-record sample, but
that scan remained much slower than binary search. The threshold of 16 is
experimental, not tuned or recommended. Binary fallback remains the default.

## Simulated cache/branch observations

These profiles use GCC/Linux/Callgrind in Docker, not the Mac timing binary.
They collect twenty repetitions after simulated warmup, with construction,
parsing, serialization, and timers excluded. The fixed 32 KiB L1 / 8 MiB LL
cache model is illustrative, not a physical Mac cache model. Do not explain
native timing ratios using these simulated misses alone.

| Uniform, 10,000 records; 6,000 lookups | Instructions | Simulated L1 data misses | Simulated branch mispredictions |
| --- | ---: | ---: | ---: |
| rnis_binary | 534251 | 11492 | 4694 |
| rnis_simd_small | 534251 | 11492 | 4694 |
| sorted_binary | 981906 | 7426 | 33494 |
| sorted_simd_scan | 273377988 | 5919721 | 6114 |
| hash_set | 144670 | 14801 | 4476 |

RNIS used fewer simulated instructions than binary search here, but incurred
more simulated L1 data misses. Its default SIMD mode has identical event totals
because no eligible fallback is visited. Raw profiles, annotations, logs, model
parameters, image ID, tool versions, compiler flags, and binary hashes are
retained in `cache/`. `cache-small/` records the separate forced-fallback case.

## Reproduce

```sh
python -m benchmarks.native_sweep
python -m benchmarks.plot benchmarks/results/native/default/*.json --output-dir benchmarks/plots/native --metrics build_ms hits_batch_ns in_range_misses_batch_ns retained_bytes peak_bytes
python -m benchmarks.plot benchmarks/results/native/small-fallback/*.json --output-dir benchmarks/plots/native-small --metrics hits_batch_ns build_ms
docker build -t rnis-research:local -f native/Dockerfile native
python -m benchmarks.native_profile benchmarks/results/native/default/uniform-10000.input --output-dir benchmarks/results/native/cache
python -m benchmarks.native_profile benchmarks/results/native/small-fallback/sequential-32.input --output-dir benchmarks/results/native/cache-small --algorithms rnis_binary rnis_scalar_small rnis_simd_small --max-depth 1 --max-buckets 2
```

The 21 selected plots are generated as PNG/SVG and excluded from Git.
See `docs/native-performance.md` for domain/API constraints, measurement
definitions, sanitizer evidence, and future work. Native learned-index
integrations and physical hardware counters remain open. GPU work is optional
and deferred. Python implementations are unchanged.

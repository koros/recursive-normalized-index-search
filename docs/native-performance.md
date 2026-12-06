# Native performance experiments

Milestone 5 introduces a separate C++17 static integer multiset index in
`native/include/rnis.hpp`. Python `RNIS`, experimental mappings, and ordered
classes are unchanged. No Python/native timing ratio is presented as an
algorithmic advantage. The native suite compares equivalent **membership**
operations using the same compiler, flags, input, and queries.

## Representation and arithmetic

The native index stores node records, 32-bit child indices, fallback keys, and
fallback counts in four contiguous vectors. Empty children use a reserved
32-bit index. No stored node owns a heap pointer to another node. Construction
still uses temporary bucket vectors and hash-based duplicate aggregation;
contiguous permanent storage does not imply allocation-free construction.
Nodes are appended in construction order; this is an initial layout, not a
cache-optimal layout claim. Capacity and `sizeof(Node)` are recorded.

Keys are signed 64-bit integers, counts unsigned 64-bit, and configuration uses
a positive finite double alpha, depth at most 128, and a 32-bit bucket cap of at
least two. GCC/Clang `unsigned __int128` arithmetic computes the original rule
`min(B-1, (key-lo)*B//(hi-lo))` exactly over that domain. Subtraction is performed
in unsigned arithmetic to avoid signed overflow for `INT64_MIN`/`INT64_MAX`.
Partition endpoints separate as in Python; remaining collisions become sorted
fallback arrays at the depth limit. Search returns multiplicity and bucket steps.
The node-index limit is checked before insertion. Native range queries, updates,
and adaptive mappings are not implemented in this first native version.

This narrows the Python key domain explicitly: huge Python integers are never
truncated. The original `10**100` adversary is rejected. A separately labeled
`adversarial64` input uses a dense low-end cluster plus `INT64_MAX`. Native miss
generation respects representability: it uses whichever side of the range has
available integers and skips external misses if both extreme values are present.
The archived USGS timestamps fit unchanged in the native domain.

## Native baselines and SIMD

The suite contains:

- RNIS with binary fallback search (`rnis_binary`, the default native algorithm).
- RNIS with scalar scans for fallback arrays of at most 16 distinct keys.
- The same small-fallback policy using explicit SIMD equality scans.
- Sorted vectors with binary search, interpolation search, scalar scans, or SIMD
  scans. Their build copies and sorts the same input, retaining duplicates.
- A native `std::unordered_set` reference; build includes hashing and deduplication.

RNIS retains multiplicities while the hash set does not; sorted arrays retain
duplicate records. Their representations support different additional operations,
so memory comparisons must retain that qualification.

Explicit SIMD compares two 64-bit keys per 128-bit load: NEON on AArch64, SSE2
on supported x86 builds, otherwise a scalar fallback. Odd tails are checked
without reading beyond the array. The SSE2 implementation compares pairs of
32-bit lanes to obtain exact 64-bit equality. The emitted backend is recorded.
Compiler auto-vectorization is disabled for **all** algorithms to isolate this
explicit comparison; all flags and binary hashes are saved. Other optimizations
remain enabled. This is not vectorized bucket division, tree traversal, or GPU
search. Ordinary RNIS workloads may have no fallback nodes; the small-fallback
sweep explicitly forces two 8/16-key terminals to exercise the SIMD path.

The [Arm intrinsic reference](https://arm-software.github.io/acle/neon_intrinsics/advsimd.html)
is the primary API reference for NEON loads and equality operations. No intrinsic
throughput claim is inferred from its availability.

## Build and correctness

Run from the repository root after installing `.[dev,benchmark]`:

```sh
python -m benchmarks.native_build --test
python -m benchmarks.native_build --test --sanitize undefined
python -m pytest
```

The build helper chooses Clang or GCC, honors a `CXX` command, records its
version/flags, and caches binaries by source and flags. CMake is not required.
On macOS it explicitly selects the developer SDK and C++ header path. The local
Apple AddressSanitizer runtime failed before test startup, so combined address
and undefined-behavior checks were run successfully in Linux instead. UBSan,
optimized NEON, and the disabled-SIMD fallback were tested locally. The Linux
container also validates the allocation-instrumented binary with sanitizers.
The x86 SSE2 path is covered by the added native CI job when it runs; it was not
executed on this ARM host. Python property tests compare native counts and
bucket-step paths against `RNIS` across full-range int64 inputs and depth caps.
C++ tests independently check seeded cases against `std::map`, interpolation,
empty/singleton/duplicate inputs, invalid configs, extrema, and SIMD tails.

```sh
docker build -t rnis-research:local -f native/Dockerfile native
docker run --rm -v "$PWD:/work" rnis-research:local sh -ec '
  mkdir -p native/build
  g++ -std=c++17 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer -I native/include native/tests.cpp -o native/build/tests-linux-sanitized
  ASAN_OPTIONS=detect_leaks=1 native/build/tests-linux-sanitized
'
```

`.clang-format` defines C++ formatting. The container provides clang-format 14;
check with `clang-format --dry-run --Werror` on the five C++ source/header files.
The new native workflow runs format, sanitizers, and SIMD/scalar oracle checks.
Existing Python CI also runs native parity tests when its compiler is available.
Generated binaries, manifests, and container scratch files stay in ignored
`native/build/`. No project license is selected and no artifacts are published.

## Timing and allocation protocol

```sh
python -m benchmarks.native --n 10000 --queries 1000 --trials 5 --distribution uniform --output benchmarks/results/native/example.json
python -m benchmarks.native_sweep
python -m benchmarks.plot benchmarks/results/native/default/*.json --output-dir benchmarks/plots/native --metrics build_ms hits_batch_ns in_range_misses_batch_ns retained_bytes peak_bytes
python -m benchmarks.plot benchmarks/results/native/small-fallback/*.json --output-dir benchmarks/plots/native-small --metrics hits_batch_ns build_ms
```

Each algorithm/trial runs in a fresh process. Input parsing and process startup
are excluded from the C++ timers. Each process builds and queries a warmup index,
then builds a fresh timed index, validates each answer outside timers, measures
a lookup batch, and separately records individual latency samples. Algorithm and
workload measurement order are randomized by the Python seed and retained in
JSON. Query sequences remain identical between algorithms. Timed checksums keep
results observable; correctness is verified again after timing. Index destruction
is excluded. Processes avoid allocator-state carryover between algorithms, but
warmup still affects their own allocator/cache state.

The C++ `steady_clock` period and steadiness are recorded separately from the
Python wrapper clock. Clock overhead is recorded but not subtracted. Individual
nanosecond samples often approach timer resolution and are not substitutes for
batch averages. All results are warm-cache membership measurements.

Memory is measured with a **separate binary** that replaces ordinary C++
new/delete to count requested live and peak allocation payload bytes during
construction. All experiment containers use ordinary alignments. The tracker
includes temporary hash counts, partition vectors, sorting buffers, and retained
vectors; input/query buffers were allocated earlier and excluded. Objects are
destroyed inside the tracking scope, and escaped tracked allocations are rejected.
It excludes malloc metadata, the tracker's own headers, allocator fragmentation,
stack memory, and process RSS. Over-aligned/manual C allocations are outside this
tracker's contract; do not add third-party libraries without validating their
allocation behavior. None of this bookkeeping is linked into the timing binary.

JSON preserves compiler/version/flags, source and binary hashes, host hardware,
Git revision and dirty state, per-trial build/lookup measurements, raw latency
samples, exact requested-allocation measurements, and native structure stats.
Each result has a companion `.input` file preserving every key and query plus
its checksum. Seeded reconstruction and the exact input are both available.
Do not pool files from different compilers, flags, configs, or environments.
The plotting source signature separates these results from Python experiments.

## Cache and branch profiling

```sh
python -m benchmarks.native_profile benchmarks/results/native/default/uniform-10000.input --output-dir benchmarks/results/native/cache
```

The profiler compiles a separate GCC Linux binary in Docker and uses Callgrind
cache/branch simulation. Instrumentation starts **after** construction and input
parsing. One query pass warms the simulated caches with event collection disabled;
then only twenty repetitions of the lookup/checksum loop are collected. Timers,
JSON serialization, construction, and parsing are excluded. All algorithms use
the same query file and model. Raw Callgrind files, inclusive annotations, compiler
and tool versions, Docker image ID, commands, and event totals are retained.
The parser accepts omitted trailing zero counters and reads final totals when a
reset produces a zero summary header.

The illustrative cache model is 32 KiB/8-way instruction and data L1 caches and
an 8 MiB/16-way last-level cache, all with 64-byte lines. It is **not** a model of
this Mac's physical cache hierarchy. These are simulated instruction/cache/branch
events, not hardware counters or native latency measurements. Callgrind's
[official manual](https://valgrind.org/docs/manual/cl-manual.html) documents the
separate instrumentation/collection controls. Valgrind's
[cache-model caveat](https://valgrind.org/docs/manual/cg-manual.html) warns that
basic simulation does not reproduce modern hardware behavior; physical-counter
work remains necessary for hardware-specific conclusions. A Linux `perf` study
should record CPU affinity, counter permissions, multiplexing, frequency policy,
and events, rather than rebrand simulation as physical cache misses.

The Docker recipe records a reproducible workflow, not bit-for-bit future package
availability: Debian security packages can change. The actual image ID, compiler,
libc/libstdc++ and Valgrind versions are archived with each profile.

## Limits and next experiments

The small archived sweep validates this workflow, not broad superiority. Inspect
build/lookup/memory separately and retain negative results. Compare explicit SIMD
with its scalar-scan control as well as binary search; a scan can win or lose
because its algorithm differs, independently of vector instructions. Larger
working sets, independent seeds, CPU controls, layout alternatives, and physical
counters remain needed for a performance study. PGM/RMI/ALEX/IST native integration
is still open; no surrogate is labeled as one of those indexes. See
[related work](related-work.md) for the existing architectural comparison.

GPU batch construction/search is optional in the plan and is deferred. No GPU
implementation, benchmark, or speedup is claimed. Native baseline correctness,
measured CPU tradeoffs, and representative batched workloads should precede it.

# Native RNIS experiments

See [native performance methodology](../docs/native-performance.md).

- `include/rnis.hpp`: contiguous static int64 index and native search kernels.
- `tests.cpp`: independent C++ oracles, configuration/extreme/tail checks.
- `probe.cpp`: count/path parity protocol used by Python property tests.
- `bench.cpp`: timing, separately compiled allocation instrumentation, and
  optionally client-controlled Callgrind collection.
- `alloc.hpp`: requested-allocation accounting for the memory binary only.
- `Dockerfile`: isolated Linux GCC, Valgrind, and formatting tools.

Build from the repository root using `python -m benchmarks.native_build`.
Generated files are ignored under `native/build/`. The implementation requires
Clang or GCC with unsigned 128-bit integer support; MSVC is not supported.
No range/update/adaptive native API is provided yet, and no license is selected.

## Sorting

`include/rnis_sort.hpp` adds stable int64-key / uint64-payload RNIS sorting,
explicit pure/hybrid modes, and native merge/radix references. `sort_bench.cpp`
provides oracle-checked timing/probe and separately compiled allocation modes.
See [API](../docs/native-sorting-api.md), [runtime study](../docs/native-sorting.md)
and [cache simulation](../docs/native-sorting-cache.md). Run
`python -m benchmarks.native_sort --run` to collect a fresh study.

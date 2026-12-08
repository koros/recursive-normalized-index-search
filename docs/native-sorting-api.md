# Native stable RNIS sorting API

`native/include/rnis_sort.hpp` provides C++17 functions in `rnis_sorting`.
This is an experimental addition; Python sorting and native search APIs retain
their existing behavior. Clang/GCC unsigned 128-bit support is required.

```cpp
#include "rnis_sort.hpp"
using namespace rnis_sorting;
std::vector<Record> input{{2, 10}, {1, 20}, {2, 30}};
Config config;
Metrics metrics;
auto result = sort(input, config, &metrics);
// {(1,20), (2,10), (2,30)}; input is unchanged.
```

A `Record` has a signed 64-bit key and unsigned 64-bit payload. Payloads are
opaque: their order is preserved for equal keys, and no payload comparison
participates in sorting. There is no arbitrary callback, Python binding or
variable-size payload API. Keys beyond int64 require the existing Python sorter.

`Config` defaults: hybrid enabled, alpha 1, maximum depth 32 (root zero), small
partition threshold 32, maximum buckets 65,536, cumulative bucket slots one
million, input items one million. Alpha must be positive and finite; maximum
buckets must be in [2, UINT32_MAX]. Other limits use `size_t` and permit zero.
These limits count items/slots, not bytes or process RSS. Configuration errors
raise `std::invalid_argument`; guard failures raise `Limit`; allocation failures
propagate normally. Input remains unchanged even on failure. Metrics are reset
after successful configuration validation and may be partial on exceptions.

Pure mode (`hybrid=false`) raises on depth or bucket-budget guards. Hybrid uses
`std::stable_sort` at those guards or small partitions. This is an explicit native
fallback difference from Python Timsort; there is no insertion fallback option.
All-equal and singleton partitions terminate before guards. Bucket counts use
record count, with the same alpha/ceil/max-bucket expression as Python sorting.

Signed keys map to ordered uint64 values by flipping the sign bit. Subtraction
then spans the full int64 domain without signed overflow; unsigned 128-bit
multiplication computes `(key-lo)*B/(hi-lo)` exactly. The maximum endpoint is
clamped to B-1. Stable input-order scatter and monotone bucket order preserve
equal-key order and globally order the output. The histogram is reused as prefix
cursors and then bucket ends. DFS queues only nontrivial regions. A record vector,
reusable scatter vector, current cursor vector and disjoint pending regions
replace per-record nodes or per-bucket record vectors.

With unit-cost fixed-width arithmetic, partition work is O(n(H+1)+S), where S is
cumulative bucket slots. Auxiliary record/index storage is O(n+Bmax), plus any
hybrid fallback allocation. Local fallback complexity follows the C++ standard
library implementation; no unconditional linear-time claim is made.

The command-line worker is an experiment protocol, not a supported general CLI:
`sort_bench ALGORITHM {probe,measure} [WARMUP]`. Standard input contains seven
header fields (`n alpha max_depth min_partition max_buckets max_slots max_items`)
followed by n signed keys. It creates payloads from input positions. Status 3
means a pure/input guard; status 2 means invalid input or oracle failure. Probe
mode emits routing metrics and full key/identity output. Measure mode emits
elapsed nanoseconds, requested-allocation peak and retained bytes (the latter
two are zero in the uninstrumented binary). The worker caps input at one million.

Build: `build_targets(("sort_bench", "sort_memory"))` from
`benchmarks.native_build`. Only `sort_memory` overrides allocation functions.
Its requested-byte counts exclude allocator overhead, existing inputs/oracles
and process RSS. Both binaries validate the actual result outside measurement.
All stable algorithms must exactly match a stable record oracle; `std_sort`
checks sortedness and original-identity permutation because it is unstable.

## Validation

`tests/test_native_sort.py` compares C++ stable identities, routing counters and
guard reasons against Python flat RNIS under randomized configurations. It also
checks every native reference, allocation mode, extremes, duplicates, empty
inputs and invalid headers. `tests/test_native_sort_study.py` rejects corrupted
sources, checksums, measurements and incomplete evidence.

```sh
python -m pytest tests/test_native_sort.py --no-cov
RNIS_NATIVE_SORT_SANITIZE=undefined python -m pytest tests/test_native_sort.py --no-cov
```

Linux CI runs the same native tests with `RNIS_NATIVE_SORT_SANITIZE=address,undefined`.
Locally, the host UBSan suite passed; the macOS AddressSanitizer runtime failed
before program initialization. Separate Linux ASan/UBSan boundary smoke checks
passed. CI configuration is included; no remote CI execution is claimed.

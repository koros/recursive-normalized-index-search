# Pinned native learned-index comparison

This optional cohort runs actual upstream PGM and ALEX code through explicit
adapters, alongside native RNIS, sorted counts, and hash counts. It does not
change RNIS's static mapping. See the [initial measured results](learned-results.md). It extends the historical v1 research report;
its measurements must not be pooled with the earlier native cohort.

## Reproduce

```sh
python -m benchmarks.learned_build --fetch --test
python -m benchmarks.learned_build --test --sanitize undefined
RNIS_REQUIRE_LEARNED=1 python -m pytest --no-cov tests/test_learned.py
python -m benchmarks.learned --n 10000 --queries 100 --trials 3 --warmup 1 \
  --distribution uniform --output benchmarks/results/learned/uniform-10000.json
python -m benchmarks.learned_audit benchmarks/results/learned/*.json
python -m benchmarks.plot benchmarks/results/learned/*.json \
  --output-dir benchmarks/plots/learned
```

Fetching is explicit; ordinary pytest never downloads dependencies. Compilers
must support C++17 and 128-bit integers. The build verifies exact commits, Git
trees, pristine upstream caches, license text hashes, patches, and prepared
header hashes. Upstream caches and binaries live in ignored `native/build`.
The result records compiler, flags, dependency and patch hashes, binary hashes,
hardware, seed, configuration and exact input. See
[third-party attribution](../native/THIRD_PARTY.md).

## Common protocol

Every comparator stores integer keys with unsigned 64-bit multiplicities.
Build timings include counting duplicates and any sorting/model construction.
PGM, ALEX and sorted counts first aggregate with an unordered map and sort unique
key/count pairs. Hash counts and RNIS use their own builders. Lookup timing tests
membership through the count API; oracle tests separately verify multiplicity.
Input and queries must be exact integers in `[-2^52, 2^52]`; they are rejected
outside that domain, never clipped or rescaled. The `outlier52` dataset is a dense
cluster with one `2^52` outlier, distinct from the earlier `adversarial64` dataset.
Real timestamps retain their original values.

All six wrappers scan input for actual min/max bounds and apply the same outer
bounds check on lookup. Thus out-of-range miss timing mainly measures this
common guard, not model lookup. Empty and singleton cases are supported. PGM
corrects its predicted interval with bounded `lower_bound`; there is no hidden
whole-array fallback. ALEX bulk-loads unique pairs, except a singleton uses
`insert` to avoid degenerate bulk-load arithmetic. No updates occur after build.

PGM variants use epsilon 16 or 64, recursive epsilon 4, default `float` slopes,
and one thread without OpenMP. ALEX uses expected insert fraction 0.0 (read-only),
16 MiB maximum node size, approximate model computation enabled and approximate
cost computation disabled. These are declared configurations, not a tuning study.
Trials randomize algorithm and workload order, perform warmup, and validate
answers outside timing. Raw per-query samples and build/lookup timings are kept.
A separate binary tracks requested live/peak C++ allocation payload bytes;
allocator overhead and process RSS are excluded. PGM's reported model bytes
exclude the key/count arrays; use allocation results for full wrapper storage.

## Adaptations and limits

The labels `pgm16_adapted`, `pgm64_adapted`, and `alex_portable` deliberately
identify modified build copies. Original pinned checkouts remain unchanged.

* ALEX's x86 bitmap intrinsics are replaced by compiler builtins with explicit
  zero semantics; unused CPUID probing is disabled in this build. Its
  `extract_rightmost_one` uses unsigned subtraction to repair signed overflow
  at bit 63, reproduced with UBSan. Teardown saves a derived pointer before
  destruction instead of downcasting after the object lifetime ends; Linux
  UBSan exposed that issue.
* PGM's construction-time sentinel comparison evaluates the estimate in
  `long double` before comparison, avoiding a reproduced out-of-range
  floating-to-`size_t` conversion. Model fitting and hot lookup code are unchanged.

These narrow repairs are recorded in `native/patches`; they are not claims that
all upstream APIs or numeric domains are repaired. Tests cover this bounded
integer, static multiset protocol. The portability variant is not an untouched
x86 ALEX build or a claim about best attainable ALEX performance. Hardware-counter
profiling, broader tuning, RMI and interpolation search trees remain further
work. The separate seed-level study below adds three seeds and one larger size. Small smoke measurements establish integration
and reproducibility, not superiority or novelty.


## Seed-level scale study

The [measured seed-level study](learned-seeds.md) records results and limitations.
Install `pip install -e '.[dev,benchmark]'` to regenerate its figures.

`python -m benchmarks.learned_study --run --directory /tmp/rnis-learned-seeds`
runs a separate fixed study: seeds 7, 19 and 43; 10,000 and 100,000 records;
uniform, clustered and outlier52 inputs; three trials and 300 queries per
available workload. Configuration order is randomized with a recorded fixed
seed. The command refuses to overwrite its destination. Use `--audit` with that
directory to verify raw records without generating figures or downloading
external headers.

Aggregation takes a median within each seed, then an equally weighted median
and observed range across seed medians. It does not pool repeated trials into
independent observations. The outlier multiset is fixed across seeds; only
permutation and query selection change. Clustered inputs share a possible
200-key support. This study addresses seed sensitivity and one larger size,
not generalization across machines or independent real-world datasets.

# Reproducible membership benchmarks

The preserved baseline is commit `2182789`. This harness changes no RNIS mapping.
These measurements compare implementations of **membership**, not multiplicity,
range queries, or update support. They do not establish novelty or general superiority.

## Run and plot

From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev,benchmark]'
python -m benchmarks.run --distribution uniform --n 1000 --queries 1000 --trials 5 --warmup 1 --output benchmarks/results/uniform-1000.json
python -m benchmarks.run --distribution uniform --n 10000 --queries 1000 --trials 5 --warmup 1 --output benchmarks/results/uniform-10000.json
python -m benchmarks.plot benchmarks/results/uniform-*.json --output-dir benchmarks/plots
```

`python benchmarks/run.py` remains supported. JSON schema version 1 replaces the
old smoke runner's `config/results` structure with raw `trials` and `allocations`.
`--queries` now means the count **per workload**, rather than total queries. `requirements-benchmark.lock`
records exact dependencies for the Python 3.13 development environment. Install
that file followed by `pip install -e .` to reproduce those versions. Other
Python versions may need the declared dependency ranges instead.

## Algorithms and fairness

All algorithms consume the same shuffled integer input, including duplicates,
and receive identical query sequences. Construction includes counting, sorting,
or hashing as appropriate. RNIS, binary search, and interpolation search have
Python traversal loops. Sorting is Python's built-in sort for both sorted-array
baselines. `bisect_native` and `set_native` are explicitly labeled CPython-backed
practical references; they are not evidence of relative asymptotic performance.
RNIS retains multiplicities even though only membership is timed. Sorted-array
baselines keep duplicates, while sets discard them. Memory comparisons therefore
include different supported representations; these are explicit tradeoffs.

## Inputs and queries

Synthetic inputs: uniform, sequential, Gaussian, exponential, two clusters,
duplicate-heavy (ten possible keys), and adversarial (a dense low-end cluster
plus the outlier `10**100`). The last case stresses linear interpolation and
RNIS collision/depth fallback; it is a specific stress case, not an exhaustive
worst-case analysis. Python integer arithmetic costs grow with key size.

Each workload has `--queries` lookups. Hits sample input records, so duplicate
keys have proportionally greater hit probability. Out-of-range misses alternate
below and above input bounds. In-range misses uniformly choose a nonempty gap
between successive distinct keys, then choose an integer uniformly within that
gap. This is **gap-uniform**, not uniform over all absent integers. Dense or
single-key datasets have no such gap and record an explicit skip. Three
workloads are reported independently; no mixed hit-ratio result is implied.

The real input is an archived [USGS earthquake catalog](https://earthquake.usgs.gov/fdsnws/event/1/)
response for 2024-01-01 through 2024-01-02, containing 471 event records when
retrieved. Keys are the integer epoch-millisecond `properties.time` values
([USGS format](https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php)).
The original GeoJSON and a provenance manifest retain the URL, retrieval time,
record count, and SHA-256. `--distribution timestamps` uses this local snapshot
without network access. It samples without replacement up to `--n`, records
actual size, and never pads or invents timestamps. `--timestamps PATH` selects
another USGS-format snapshot. `python -m benchmarks.fetch_timestamps` explicitly
refreshes the archive; catalog revisions can change its contents and checksum.

## Measurement protocol

- The seed controls dataset shuffling, query generation, warmup order, and
  randomized algorithm and workload order. Identical inputs are reused across
  trials. Warmup builds and looks up every query, for each algorithm.
- Each trial builds a fresh index, then validates every query outside timing.
  Batch timing reports total time and nanoseconds per lookup, including Python
  loop/function-call and hit aggregation overhead. Queries are warm-cache.
- A separate per-query pass records all raw latency samples and nearest-rank
  p50/p95/p99. Timer overhead is measured separately and **not subtracted**;
  especially short operations are dominated by measurement overhead. Batch
  averages and individual latency percentiles measure different things.
- Garbage is collected before each timed build; cyclic GC is disabled during
  timed build and lookup and restored afterward. Index destruction is excluded.
- Memory uses separate repeated builds under `tracemalloc`, with GC enabled in
  the normal CLI. Retained and peak **additional traced Python allocation bytes**
  exclude the already-allocated input and shared key integers. They are not total
  object footprint, process RSS, or cache usage. Retained allocations are measured
  after a post-build GC while the index stays alive, excluding temporary cycles
  and cleared freelist caches. Peak covers both construction and that cleanup.
  Tracing never overlaps timings. The original milestone-2 smoke archive predates
  this post-build cleanup and is preserved with its earlier source revision;
  its retained values may include temporary cached allocations.
- JSON includes every trial, algorithm/workload execution order, latency sample,
  allocation sample, RNIS stats, seed/config, dataset/query checksums, hardware,
  Python version, clock details, Git commit, dirty state, and source checksum.
  Timings vary with thermal state, background load, allocator behavior, and OS.

Plots keep build time, lookup time, and allocations separate. Each point is the
median across trials; bars span observed minima and maxima, not confidence
intervals. Lookup p50/p95/p99 plots summarize the corresponding per-trial
percentile. The plotter rejects files with differing core configs, source hashes,
or runtime environments rather than silently combining them. Size and
input distribution may vary. Do not combine files from differing timestamp
snapshots or seeds unless that pooling is intentional.

## Archived smoke experiments

`benchmarks/results/smoke/` holds a small validation sweep, not a publishable
performance study. `python -m benchmarks.smoke` regenerates it with 100 and 300
input records, 100 queries per workload, three trials, one warmup, seed 42,
and uniform, adversarial, and archived timestamp inputs. The plot command is:

```sh
python -m benchmarks.plot benchmarks/results/smoke/*.json --output-dir benchmarks/plots/smoke
```

Generated plots can be recreated from raw JSON. Larger sizes, more independent
seeds, CPU controls, alternative hit distributions, and broader adversarial and
real datasets are needed before drawing research conclusions. Learned indexes,
interpolation search trees, and distribution sorting belong to later milestones
and require verified literature and equivalent implementations.

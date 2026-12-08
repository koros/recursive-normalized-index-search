# RNIS — recursive normalized index search
Experimental static integer index. No novelty or performance superiority is claimed.

## Research report

The [research report](docs/research-report.md) contains proof arguments,
audited results, figures, related work, and open questions. Run
`python -m benchmarks.report --check` to verify its evidence and generated tables;
this requires the recorded Git history. No novelty or broad performance advantage
is claimed.

The optional [pinned PGM/ALEX comparison](docs/native-learned.md) adds actual
native learned-index implementations with documented portability repairs and a
separate common multiset protocol. See the [initial results and plots](docs/learned-results.md).
The [seed-level scale study](docs/learned-seeds.md) extends this to three seeds
and up to 100,000 input records, with audited raw data and seed-level summaries.

## Run locally
```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
python demo.py --alpha 2 --target 5
python -m unittest discover -s tests -v
python benchmarks/run.py --n 10000 --distribution exponential
```
Alternatively use `PYTHONPATH=src` with Python commands without installing dependencies.

Read AGENTS.md for Codex handoff and docs/design.md for algorithm details. Benchmark output is JSON; the baseline measures membership, not count or range queries. See [benchmark methodology](docs/benchmarks.md) for repeated trials, workload definitions, allocation measurements, raw JSON, and plotting. Small smoke runs are not publication-quality evidence.

## Development checks

After installing `.[dev]`, run:

```sh
ruff check .
ruff format --check .
python -m pytest
pre-commit install
pre-commit run --all-files
```

Pre-commit hooks use the repository's `.venv/bin/ruff`; create `.venv` as shown
above. Pytest includes the original unittest suite and Hypothesis Counter-oracle
tests, reports branch coverage, writes `coverage.xml`, and enforces 95% coverage.
CI runs these checks and the demo on Python 3.10–3.14. The unittest command alone
only runs the original smoke tests. See [API and invariants](docs/api.md), including
explicit validation changes from the preserved baseline commit `2182789`.

For the exact development dependency versions used during hardening, install
`pip install -r requirements-dev.lock` before `pip install -e .`. The lock records
the Python 3.13 development environment; CI installs the declared dependency
ranges to check compatibility across supported Python versions.


## Comparison plots

Install `pip install -e '.[dev,benchmark]'`, then run `python -m benchmarks.smoke`
and `python -m benchmarks.plot benchmarks/results/smoke/*.json --output-dir benchmarks/plots/smoke`.
The harness includes Python binary and interpolation search plus native-backed
`bisect` and `set` references. It separates build time, hit/miss lookup timing,
and traced allocations. See the methodology before interpreting results.


## Experimental mappings

Milestone 3 adds opt-in `rnis.experimental.AdaptiveRNIS`: linear, fixed-point log,
integer sqrt, quantile-piecewise, and per-node adaptive selection. The original
`RNIS` is unchanged. See [mapping definitions and experiments](docs/adaptive-mapping.md)
and [verified related-work comparisons](docs/related-work.md). Run
`python -m benchmarks.adaptive` to reproduce the small mapping sweep. This is
not a claim of novelty or a native head-to-head benchmark against learned indexes.

## Ordered queries and buffered updates

`rnis.ordered.OrderedRNIS` adds range pruning and strict/inclusive predecessor
and successor queries over baseline construction. `OrderedAdaptiveRNIS` applies
the same ordered routing to experimental mappings. Both are static snapshots.
Run `python examples/ordered_queries.py`; see [ordered API and costs](docs/ordered-operations.md)
and the separate [insertion/deletion and rebuild design](docs/update-design.md).

`rnis.buffered.BufferedRNIS` adds signed count deltas and explicit synchronous
rebuilds over an immutable ordered base. Iterators capture their state at call
time. Run `python examples/buffered_updates.py`; see the
[buffered API, locking and costs](docs/buffered-operations.md).

## Native performance work

The separate C++17 implementation uses contiguous node/child/fallback arrays,
exact int64 routing, and opt-in SIMD fallback scans. Run
`python -m benchmarks.native_build --test` and `python -m benchmarks.native_sweep`.
See [native methodology](docs/native-performance.md) for same-language baselines,
allocation accounting, cache/branch simulation, plotting, and limitations.
Python implementations remain unchanged.


## Phase II: standalone sorting

The [Phase II assessment](docs/phase2-assessment.md) preserves the existing
search baseline and maps completed/overlapping work. The expanded
[GitHub roadmap](docs/phase2-roadmap.md) tracks logical milestones 7–17.

```sh
pip install -e '.[dev,benchmark]'
rnis sort --values "8,1,5,3,10" --variant baseline
rnis benchmark sorting --profile quick --output-dir /tmp/rnis-sorting
python -m benchmarks.sorting_report --check
```

See the [stable sorting API, guards and bounds](docs/sorting.md) and
[sorting measurements and figures](docs/sorting-results.md). The baseline
partitions mathematically and raises at resource guards; the hybrid uses an
explicit stable fallback. Flat/native/parallel/GPU sorting remain future work.

The [expanded sorting comparison](docs/sorting-comparison.md) compares both RNIS
variants with quick, merge, heap, insertion, counting, radix, recursive bucket
and production built-in sorting at larger sizes and across input orders.

The active focus is RNIS-Sort: improve its runtime and allocation costs while
keeping the original mapping and established sorting references available.
Profile measured bottlenecks before choosing an optimization. Retired comparison
work is listed separately in the [experiment archive](docs/archived-experiments.md).

The [flat-buffer RNIS experiment](docs/sorting-flat.md) follows measured tuple,
bucket-header and terminal-processing costs. It is opt-in (`--layout flat`);
[seed-level runtime and memory results](docs/rnis-sort-layout.md) compare it
with unchanged bucket baseline/hybrid and production built-in sorting.

Native sorting: [API](docs/native-sorting-api.md),
[reproducible native comparison](docs/native-sorting.md), and
[separate cache simulation](docs/native-sorting-cache.md).

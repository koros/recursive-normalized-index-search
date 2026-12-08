# Codex handoff
Preserve the baseline and create a reproducible research project. First inspect code, run tests and demo, then propose GitHub milestones/issues (create remotely only after user approval and repository confirmation). Do not claim novelty without literature review.

## Milestones
1. Baseline hardening: format with Ruff, enforce lint/format and pre-commit, add Hypothesis oracle tests, coverage reporting and CI; test huge integers, duplicate-heavy data, invalid configs, depth fallback and ordered ranges. Document public API and invariants.
2. Benchmarks: add interpolation search, fair same-language baselines, in-range misses, repeated trials, warmup, randomized order, memory and latency percentiles; record hardware, seed, commit and configuration. Keep raw JSON and plotting scripts. Compare build and lookup separately. Add adversarial and real timestamp datasets.
3. Adaptive mapping: compare linear, log, sqrt and piecewise models; account for selection/evaluation costs and preserve monotonicity. Measure bucket occupancy, depth and memory. Compare against interpolation search trees and learned indexes (PGM, RMI, ALEX), and recursive distribution sorting. Verify citations.
4. Extended operations: efficient range pruning, predecessor/successor, insertion/deletion design and rebuild policies. Keep static baseline immutable.
5. Performance: Rust/C++ contiguous layout, cache profiling, SIMD, then optional GPU batch construction/search. Compare equivalent implementations, not Python versus native libraries alone.
6. Research report: formal bounds, assumptions, negative results, reproducibility and literature review.

Use small reviewable commits, tests before optimization, explicit API changes, no fabricated results. Ask before selecting a license or publishing. Do not silently change baseline mapping.


## Phase II — sorting and expanded research

Use the same repository. Keep the original six milestones and historical
archives intact. The expanded logical milestones 7–17, acceptance criteria,
issue dependencies and actual GitHub URLs are in `docs/phase2-roadmap.json`.
The user-approved Phase II brief explicitly authorized creating those remote
milestones/issues; repository identity was confirmed. Do not duplicate them.
Project-board inspection needs `read:project` permission and remains unavailable.

Start with stable integer-key RNIS-Sort baseline and bounded hybrid variants,
then validated same-input sorting references and generated plots. Sorting bucket
counts use partition record count, unlike the search index's distinct-key count.
The pure baseline raises on guards; only the hybrid may use conventional fallback.
Do not silently convert a failed baseline into a hybrid result. Logical input and
bucket-slot budgets are not hard byte/RSS limits. Keep timing, traced-memory and
instrumentation passes separate; label Python reference and production tracks.
Use tiny bounded CI suites, record skips/timeouts, and preserve raw measurements.
Do not create empty modules for future flat/adaptive/native/GPU phases. Add
actual implementations incrementally after oracle tests and verified citations.
Ask before selecting a project license or publishing code/reports; creating the
requested planning issues is not authorization to deploy or publish findings.


## Current focus — RNIS

The user retired Inflection Sort from active work. Keep it out of the active
sorting registry, CLI choices, default test collection and CI. Preserve its
historical measurements and adapters for archival verification; do not erase
negative results or reintroduce the comparison unless requested. Current work
focuses on RNIS sorting runtime and allocation costs against established
references. Profile before optimizing and keep the original RNIS mapping intact.

## Native sorting handoff

`native/include/rnis_sort.hpp` is the experimental stable int64-key/uint64-payload
sorter. Keep exact 128-bit routing, pure-mode guard failures and the existing
Python baseline intact. Native hybrid explicitly uses `std::stable_sort` locally.
The recorded native study is in `benchmarks/results/native-sort/`; its generated
report is `docs/native-sorting.md`. Callgrind evidence lives separately in
`benchmarks/results/native-sort-cache/` and reports simulated Linux cache events,
not Apple M1 hardware counters. Offline checks are `benchmarks.native_sort --check`
and `benchmarks.native_sort_cache --check`. Keep the rejected provenance pilot
under `native-sort-attempt` out of rankings. Next performance validation should
expand sizes/input orders and machines before adding SIMD or broader claims.

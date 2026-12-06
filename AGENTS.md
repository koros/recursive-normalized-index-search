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

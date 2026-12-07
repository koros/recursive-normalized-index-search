# Phase II GitHub roadmap

Logical milestones retain numbers 7–17; GitHub milestone IDs differ because the remote had no original milestones. All milestones/issues remain open; partial local implementation is not completion. See [assessment](phase2-assessment.md) and [JSON plan](phase2-roadmap.json).

## [7 — RNIS sorting implementation](https://github.com/koros/recursive-normalized-index-search/milestone/1)

Baseline and bounded hybrid sorting with exact integer routing, stable record semantics, diagnostics and resource guards.

- [7.1: Standalone RNIS-Sort baseline and hybrid](https://github.com/koros/recursive-normalized-index-search/issues/1) — dependencies: none.
- [7.2: Sorting resource, stability and instrumentation contracts](https://github.com/koros/recursive-normalized-index-search/issues/2) — dependencies: 7.1.

## [8 — Comparative search benchmarking](https://github.com/koros/recursive-normalized-index-search/milestone/2)

Extend existing validated search cohorts without duplicating their completed coverage.

- [8.1: Expand search workload matrix and unsupported-operation schema](https://github.com/koros/recursive-normalized-index-search/issues/3) — dependencies: none.
- [8.2: Integrate remaining established native index comparators](https://github.com/koros/recursive-normalized-index-search/issues/4) — dependencies: 8.1.

## [9 — Comparative sorting benchmarking](https://github.com/koros/recursive-normalized-index-search/milestone/3)

Separate educational same-language references from production implementations.

- [9.1: Sorting runner and first same-input comparison suite](https://github.com/koros/recursive-normalized-index-search/issues/5) — dependencies: 7.1.
- [9.2: Verified Flashsort, Proxmap and learned-sort comparisons](https://github.com/koros/recursive-normalized-index-search/issues/6) — dependencies: 9.1.

## [10 — Dataset generation and experimental design](https://github.com/koros/recursive-normalized-index-search/milestone/4)

Reuse deterministic generators; extend distribution, ordering and resource dimensions.

- [10.1: Separate value distributions from input ordering](https://github.com/koros/recursive-normalized-index-search/issues/7) — dependencies: none.
- [10.2: Extend adversarial and real-data provenance coverage](https://github.com/koros/recursive-normalized-index-search/issues/8) — dependencies: 10.1.

## [11 — Performance curves and visualization](https://github.com/koros/recursive-normalized-index-search/milestone/5)

Automatic, auditable figures with explicit theoretical/empirical distinctions.

- [11.1: Sorting time, throughput and memory curves](https://github.com/koros/recursive-normalized-index-search/issues/9) — dependencies: 9.1.
- [11.2: Complexity, allocation and break-even analysis](https://github.com/koros/recursive-normalized-index-search/issues/10) — dependencies: 11.1, 8.1.

## [12 — Adaptive normalization](https://github.com/koros/recursive-normalized-index-search/milestone/6)

Extend existing experimental mappings without altering the linear baseline.

- [12.1: Compare global/local selectors and bucket-allocation policies](https://github.com/koros/recursive-normalized-index-search/issues/11) — dependencies: 9.1.
- [12.2: Investigate CDF, power and lightweight learned models](https://github.com/koros/recursive-normalized-index-search/issues/12) — dependencies: 12.1.

## [13 — Contiguous memory and cache optimization](https://github.com/koros/recursive-normalized-index-search/milestone/7)

Flat sorting remains distinct from the existing native contiguous search index.

- [13.1: RNIS-Sort-Flat histogram prefix-sum scatter](https://github.com/koros/recursive-normalized-index-search/issues/13) — dependencies: 7.1, 9.1.
- [13.2: Profile sparse layout, buffer reuse and SIMD candidates](https://github.com/koros/recursive-normalized-index-search/issues/14) — dependencies: 13.1.

## [14 — Unified sorting and searching](https://github.com/koros/recursive-normalized-index-search/milestone/8)

Define precise sorted-array and retained-routing operations before optimizing.

- [14.1: Specify and test unified operation semantics](https://github.com/koros/recursive-normalized-index-search/issues/15) — dependencies: 7.1.
- [14.2: Measure mixed construction-plus-query workloads](https://github.com/koros/recursive-normalized-index-search/issues/16) — dependencies: 14.1, 8.1.

## [15 — Formal mathematical analysis](https://github.com/koros/recursive-normalized-index-search/milestone/9)

Prove applicable bounds and review precedents without novelty assumptions.

- [15.1: Sorting correctness, termination and conditional bounds](https://github.com/koros/recursive-normalized-index-search/issues/17) — dependencies: 7.1.
- [15.2: Extend verified sorting literature review](https://github.com/koros/recursive-normalized-index-search/issues/18) — dependencies: 15.1.

## [16 — Native and parallel implementations](https://github.com/koros/recursive-normalized-index-search/milestone/10)

Correct equivalent native sorting first; parallel/GPU only after measured baselines.

- [16.1: Native sorting parity and standard-library comparison](https://github.com/koros/recursive-normalized-index-search/issues/19) — dependencies: 13.1, 9.1.
- [16.2: Parallel CPU and optional GPU construction/sorting study](https://github.com/koros/recursive-normalized-index-search/issues/20) — dependencies: 16.1.

## [17 — Research dashboard and publication](https://github.com/koros/recursive-normalized-index-search/milestone/11)

Local reproducible reports first; external publication requires approval.

- [17.1: Local generated search/sort research report](https://github.com/koros/recursive-normalized-index-search/issues/21) — dependencies: 11.1.
- [17.2: Consolidate research findings and publication review](https://github.com/koros/recursive-normalized-index-search/issues/22) — dependencies: 17.1, 15.2.


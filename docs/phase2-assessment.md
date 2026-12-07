# Phase II baseline assessment and execution record

## Repository decision and reproducible baseline

Continue `koros/recursive-normalized-index-search`, confirmed against its public
GitHub API and authenticated owner account. Starting checkout:
`65864eb4d2c6c2821adb2a59b0310c1a151056e4`. The original static baseline remains
`2182789`. Existing user-owned untracked `benchmarks/results/uniform-1000.json`
and `uniform-10000.json` were preserved. No license was selected and no code,
report or hosted dashboard was published.

Before sorting changes: 196 tests passed, with 100% branch coverage. The original
demo, standard and experimental search benchmark smokes, native NEON/scalar
oracles and pinned learned-index oracle passed. Archived research audits verified
26 configurations/660 trials/8 simulated profiles, and the later three-seed audit
verified 18 configurations/324 trials. Small benchmark smokes were rerun; expensive
historical timing sweeps were audited rather than treated as new measurements.
Host timing should not be compared across these separate cohorts.

## Existing work and overlap

| Area | Existing implementation | Phase II treatment |
| --- | --- | --- |
| Static RNIS | Exact integer mapping; Counter aggregation; depth fallback | Preserve source and mapping |
| Experimental mappings | Linear/log/sqrt/piecewise/adaptive | Reuse later; no baseline substitution |
| Ordered operations | Pruned ranges and neighbors | Preserve |
| Updates | Buffered signed delta, explicit locked rebuild, snapshot iterators | Preserve; dynamic policies unmeasured |
| Native search | Contiguous int64 implementation, optional SIMD, cache simulation | Reuse methodology; native sorting remains future work |
| Learned indexes | Pinned adapted PGM/ALEX, bounded common multiset domain | Preserve raw records and repair disclosures; RMI/IST/ART remain open |
| Sorting connection | Generic recursive distribution-sort reference in search benchmarks | Keep unchanged as comparator; standalone sorting adds API/contracts |
| Datasets | Eight deterministic generators, one timestamp snapshot | Reuse; add independent ordering dimensions and metadata |
| Evidence | Research report, seed-level audits and figures | Preserve historical cohorts; add separate sorting results |

Technical debt: baseline/experimental/native variants have different supported
key domains and storage semantics; Python object costs matter; global bucket
memory is not bounded by a per-node cap; hardware counters are not simulated
counter equivalents; existing adaptive selectors are not trained RMI/PGM/ALEX
models. Sorting does not settle novelty or distributional expected bounds.
Historical architecture notes describe their original evidence boundaries.

## GitHub planning

Initial remote inspection found no milestones or issues. Per the user-approved
Phase II brief, created **11 open milestones** and **22 open issues** with labels,
acceptance criteria and dependencies. Logical numbers 7–17 retain the original
six-step local roadmap; GitHub assigned its own milestone IDs starting at 1.
The [machine-readable plan](phase2-roadmap.json) records every actual URL.
All remain open pending reviewable remote code and full acceptance evidence;
local implementation does not close an entire milestone. Project boards could
not be inspected because the credential lacks `read:project`; none was created
or modified. No duplicate issues were created.

## First increment and boundaries

Implement standalone RNIS-Sort baseline and bounded hybrid, stable integer-key
records, oracle tests, logical resource budgets, metrics, a minimal CLI, and a
resumable sorting comparison. Add generated timing/memory figures and audit raw
results. Type-check the new sorting API and CLI without claiming the entire
older research codebase is typed. Use original same-language educational
references and separately label production built-in sorting.

The remaining milestones are deliberately not implemented simultaneously.
Flat/adaptive sorting, comprehensive conventional/distribution comparators,
verified Flashsort/Proxmap/learned sorting, statistical dataset families beyond
the existing generators, independent-seed sorting studies, formal expected
bounds, Rust/C++ sorting, parallel/GPU processing and the full dashboard remain
open. The initial generated HTML is a local static report, not a deployed site.


## Initial sorting increment completed locally

281 tests pass with 99.67% branch coverage across the package; the new sorting
API and CLI pass mypy. The first six-distribution suite records 12 configurations
and 252 validated sorting trials, with separate memory/diagnostic passes.
Generated [results](sorting-results.md) preserve the unfavorable production
comparison, raw JSON and all exports. Existing search evidence audits still pass.
GitHub issue comments record local progress; code/report publication and remote
review have not occurred, so milestones and issues remain open.

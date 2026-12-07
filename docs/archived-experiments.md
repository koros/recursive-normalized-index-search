# Archived experiments

## Inflection Sort — inactive

At the user's request, the project now focuses on RNIS. Inflection is excluded
from the active sorting registry, CLI selections, default pytest collection and
CI, including external-source fetching and Node parity jobs. RNIS baseline,
hybrid and established reference sorts remain active.

The complete historical measurements are retained, including favorable and
unfavorable cases. Archiving changes project scope; it does not change recorded
runtime values or imply a universal algorithm ranking.

- [Historical runtime analysis](inflection-comparison.md)
- [Historical method and source pin](inflection-method.md)
- Raw measurements: `benchmarks/results/inflection-comparison/`
- Exported figures: `docs/figures/inflection-comparison/`
- Original measurement code: `a262c68`
- Complete pre-retirement report/tool snapshot: `61e83f8`

Existing evidence can still be verified without rerunning sorting:

```sh
python -m benchmarks.inflection_comparison --check
```

The current active runner deliberately rejects Inflection. For historical
runtime reproduction, use the recorded source in a separate checkout and the
pinned upstream source/runtime described by the historical method. Do not mix
historical timings into new RNIS cohorts.

Low-level archival parity and evidence tests remain opt-in:

```sh
RNIS_TEST_ARCHIVED_INFLECTION=1 python -m pytest --no-cov tests/test_inflection.py tests/test_inflection_comparison.py tests/test_inflection_evidence.py
```

Those optional tests may need Node and the pinned external checkout. They are
not part of routine RNIS development or CI.

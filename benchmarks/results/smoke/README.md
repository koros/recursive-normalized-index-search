# Smoke experiment archive

These six measured runs validate the harness and plotting workflow. They are
not evidence for general performance or novelty claims.

Source commit: `d39a3ac` (full revision and source SHA-256 are in each JSON).
Distributions: uniform, adversarial, and archived USGS timestamps. Input sizes:
100 and 300. Each run uses five algorithms, three trials, one warmup, seed 42,
and 100 queries per workload. All algorithms see the same inputs and queries.

The working-tree dirty flag is true because the generated result directory was
untracked while this sweep ran. The benchmark and RNIS source files were clean;
all six source fingerprints are identical. Raw source data and its provenance
are archived under `benchmarks/data/`.

Recreate with `python -m benchmarks.smoke`. Plot with:

```sh
python -m benchmarks.plot benchmarks/results/smoke/*.json --output-dir benchmarks/plots/smoke
```

Plots are generated artifacts excluded from Git. Error bars represent observed
trial minima/maxima. Memory is additional traced Python allocations, not RSS.
See `docs/benchmarks.md` for the full protocol and limitations.


Historical protocol note: this archive predates post-build garbage collection
in the allocation measurement. Its retained-byte values can include transient
freelist/cache allocations. New adaptive experiments collect build garbage while
retaining the index; their peak includes construction and cleanup. Do not compare these
retained values directly across source/protocol versions.

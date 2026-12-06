# Adaptive mapping smoke results

Measured workflow validation, not a general performance study. The ten raw JSON
files retain every trial, latency sample, allocation measurement, structural
statistic, and separately profiled selection/root-evaluation measurement.

Source revision: `fe9b14ddabf7976fb0577a4700334d19f6f5ecd3`. Each file records its source hash and hardware.
Configuration: sizes 100/300, seed 42, three trials, one warmup, 100 queries
per workload, alpha 1, depth cap 32, bucket cap 65536, eight piecewise segments.
The dirty flag reflects untracked generated results, including two pre-existing
uniform benchmark files; the benchmark and RNIS sources were committed.

## Selected observations at 300 records

Values below are medians across three trials. Memory is additional retained
traced Python allocations after cleanup, not RSS or complete object footprint.
Depth is deterministic for these inputs. See the raw files for variation and
the other policies. The linear experimental control measures framework overhead.

| Dataset | Variant | Build µs | Hit ns/query | Depth | Occupied slots | Retained KiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| adversarial | rnis | 298.62 | 482.91 | 2 | 0.503 | 30.83 |
| adversarial | rnis_linear | 344.21 | 533.75 | 2 | 0.503 | 31.23 |
| adversarial | rnis_adaptive | 649.04 | 670.00 | 2 | 0.891 | 29.45 |
| clustered | rnis | 266.17 | 557.92 | 3 | 0.505 | 21.09 |
| clustered | rnis_linear | 394.67 | 654.16 | 3 | 0.505 | 25.82 |
| clustered | rnis_adaptive | 709.67 | 749.59 | 2 | 0.818 | 22.38 |
| exponential | rnis | 360.67 | 500.83 | 3 | 0.648 | 35.77 |
| exponential | rnis_linear | 598.83 | 541.25 | 3 | 0.648 | 47.27 |
| exponential | rnis_adaptive | 1181.42 | 720.00 | 2 | 0.794 | 40.61 |
| timestamps | rnis | 411.29 | 500.83 | 4 | 0.742 | 43.94 |
| timestamps | rnis_linear | 619.29 | 515.42 | 4 | 0.742 | 57.86 |
| timestamps | rnis_adaptive | 1544.71 | 499.17 | 2 | 0.764 | 53.66 |
| uniform | rnis | 370.12 | 465.00 | 3 | 0.768 | 40.75 |
| uniform | rnis_linear | 557.54 | 463.33 | 3 | 0.768 | 53.41 |
| uniform | rnis_adaptive | 1390.17 | 467.92 | 2 | 0.784 | 50.69 |

Collision minimization is not a latency objective. Across these runs, adaptive
selection often improves occupancy and reduces depth while adding substantial
construction cost; a shallower tree does not guarantee a faster lookup. This
small, single-seed sweep cannot establish a reliable speedup or ranking.

Fixed logarithmic mapping can deepen the tree and cost more lookup time; no
single transform should replace the baseline on the strength of this sweep.
Do not pool these numbers with the older milestone-2 archive: source versions
differ and the retained-allocation protocol was corrected before this sweep.

No IST, PGM, RMI, or ALEX implementation is timed here. Those comparisons are
architectural only in `docs/related-work.md`; native measurements remain open.

## Reproduce

```sh
python -m benchmarks.adaptive
python -m benchmarks.plot benchmarks/results/adaptive/*.json --output-dir benchmarks/plots/adaptive --metrics build_ms hits_batch_ns retained_bytes depth occupied_slot_fraction root_model_p50_ns model_selection_ns
```

The 35 selected plots are generated locally as PNG and SVG and excluded from Git.
Error bars show observed trial minima and maxima, not confidence intervals.
See `docs/adaptive-mapping.md` and `docs/benchmarks.md` for formulas and protocol.

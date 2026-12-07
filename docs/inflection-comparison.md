# Inflection Sort runtime comparison

Pinned user-provided source: `187f817ddecd988d5444676d4cfe4e8f770a2e17` from [InflectionSort](https://github.com/koros/InflectionSort). The original repository remains unchanged. Its animation generator is not timed: derived JavaScript cores remove yields, snapshots and counters, preserving versions 1–5; a faithful trace-free Python port covers default V5. Differential tests check these adaptations against the original source.

Host: Apple M1; Python 3.13.9 (CPython); Node v24.18.0 / V8 13.6.233.17-node.50. Measurement source `a262c6815c9414831ca5a7ac7eca4ab5ce767482`. Seed 42, three trials, one warmup, sizes 1,000/10,000, three distributions and four input orders. The Python and Node tracks have separately randomized trial orders and fresh worker processes. No cross-language speedup is attributed to the algorithm.

![Python comparison](figures/inflection-comparison/python.png)

## Same-runtime Python comparison: 10,000 random records

Median milliseconds; all Python references use identical exact integer inputs. Production built-in sorted remains explicitly labeled. Memory is peak traced Python KiB, excluding pre-existing input and allocator overhead; it is not RSS.

| Distribution | Algorithm | Median ms | Peak traced KiB | Valid / unavailable |
| --- | --- | ---: | ---: | ---: |
| adversarial | Recursive bucket | 5.656 | 1743.9 | 3 / 0 |
| adversarial | Counting | skipped | — | 0 / 3 |
| adversarial | Heap | 19.715 | 78.6 | 3 / 0 |
| adversarial | Inflection V5 (Python port) | 42.633 | 919.5 | 3 / 0 |
| adversarial | Insertion | skipped | — | 0 / 3 |
| adversarial | Merge | 14.007 | 239.9 | 3 / 0 |
| adversarial | Quick | 8.107 | 159.4 | 3 / 0 |
| adversarial | Radix | 17.820 | 879.1 | 3 / 0 |
| adversarial | RNIS baseline | 11.830 | 2203.6 | 3 / 0 |
| adversarial | RNIS hybrid | 11.443 | 2203.6 | 3 / 0 |
| adversarial | Built-in sorted | 1.319 | 117.3 | 3 / 0 |
| duplicates | Recursive bucket | 2.676 | 810.0 | 3 / 0 |
| duplicates | Counting | 0.510 | 87.7 | 3 / 0 |
| duplicates | Heap | 17.771 | 78.6 | 3 / 0 |
| duplicates | Inflection V5 (Python port) | 36.337 | 831.8 | 3 / 0 |
| duplicates | Insertion | skipped | — | 0 / 3 |
| duplicates | Merge | 13.014 | 241.1 | 3 / 0 |
| duplicates | Quick | 1.363 | 160.2 | 3 / 0 |
| duplicates | Radix | 0.763 | 266.6 | 3 / 0 |
| duplicates | RNIS baseline | 3.336 | 1345.5 | 3 / 0 |
| duplicates | RNIS hybrid | 3.326 | 1345.5 | 3 / 0 |
| duplicates | Built-in sorted | 0.493 | 113.5 | 3 / 0 |
| uniform | Recursive bucket | 5.606 | 917.0 | 3 / 0 |
| uniform | Counting | 7.520 | 1161.0 | 3 / 0 |
| uniform | Heap | 19.383 | 78.6 | 3 / 0 |
| uniform | Inflection V5 (Python port) | 41.372 | 919.4 | 3 / 0 |
| uniform | Insertion | skipped | — | 0 / 3 |
| uniform | Merge | 13.976 | 239.9 | 3 / 0 |
| uniform | Quick | 8.395 | 162.2 | 3 / 0 |
| uniform | Radix | 1.959 | 890.9 | 3 / 0 |
| uniform | RNIS baseline | 14.455 | 1856.2 | 3 / 0 |
| uniform | RNIS hybrid | 8.503 | 1856.2 | 3 / 0 |
| uniform | Built-in sorted | 0.891 | 117.3 | 3 / 0 |

## Order sensitivity and native JavaScript side panel

Python and JavaScript columns are different runtime tracks, not a shared ranking. Native JS uses finite exact safe-integer keys only, and copies, startup, validation and forced GC (via --expose-gc) are outside timing. V8 may still collect during sorting. Python disables GC during its timed pass. Neither runtime has CPU/frequency isolation. Node memory is uncollected (null), never estimated from Python.

| Distribution | Order | RNIS hybrid Python ms | Inflection V5 Python-port ms | Inflection V5 Node ms | Node built-in numeric ms |
| --- | --- | ---: | ---: | ---: | ---: |
| uniform | random | 8.503 | 41.372 | 7.864 | 1.734 |
| uniform | ascending | 8.575 | 1.055 | 0.414 | 0.246 |
| uniform | descending | 8.327 | 23.162 | 3.078 | 0.833 |
| uniform | nearly_sorted | 8.192 | 31.038 | 3.903 | 0.968 |
| duplicates | random | 3.326 | 36.337 | 5.789 | 1.260 |
| duplicates | ascending | 3.289 | 1.043 | 0.432 | 0.224 |
| duplicates | descending | 3.334 | 11.199 | 2.050 | 0.260 |
| duplicates | nearly_sorted | 3.219 | 29.242 | 3.476 | 0.908 |
| adversarial | random | 11.443 | 42.633 | skipped | skipped |
| adversarial | ascending | 11.501 | 1.051 | skipped | skipped |
| adversarial | descending | 11.637 | 1.127 | skipped | skipped |
| adversarial | nearly_sorted | 11.404 | 34.932 | skipped | skipped |

![Native JavaScript versions](figures/inflection-comparison/node.png)

## All native versions: 1,000 random safe-integer records

| Version | Uniform ms | Duplicate-heavy ms |
| --- | ---: | ---: |
| Inflection V1 | 9.301 | 9.996 |
| Inflection V2 | 2.249 | 2.243 |
| Inflection V3 | 2.309 | 2.328 |
| Inflection V4 | 1.709 | 1.626 |
| Inflection V5 | 1.198 | 1.174 |
| Node built-in numeric | 0.296 | 0.254 |

## Observed runtime tradeoff

In this cohort's random uniform case, the Python V5 port took 41.372 ms versus 8.503 ms for RNIS hybrid. For ascending uniform input, it took 1.055 ms versus 8.575 ms. Inflection benefits from detecting an already ordered run; RNIS does not use that fast path.

Descending input is not always one strict descending run: equal neighboring keys stop that run to preserve tie order. The sampled uniform and duplicate-heavy inputs contain repeated keys, so descending order can still require tournament merging. The unique-key descending outlier case takes the Python port's single-run reversal path. This distinction follows the supplied source, rather than silently changing its stability policy.

In the separate Node random-uniform case, trace-free V5 took 7.864 ms versus 1.734 ms for Node's built-in numeric sort. These are Node-specific measurements, not speedups over Python RNIS.

## Scope, guards and reproducibility

The huge 10**100 outlier is outside exact JS safe integers; all Node variants explicitly skip that unchanged dataset. Python V5 still sorts it exactly. Native V1 is capped at 2,000 items because its repeated prefix merge can be quadratic. Existing counting/insertion/radix/quick resource guards remain in place. Skips are absent from plots, not zero times. Record stability is not measured by the integer-only ports.

Inflection's run detection can benefit from ordered input; random runs require tournament merging. The Python port is a reference adaptation, not original-JavaScript performance. Timings retain one warmup, so Node JIT warmup/deoptimization and three-trial variation limit conclusions. Error bars are observed trial min–max, not confidence intervals; one seed does not establish universal superiority. Prior sorting cohorts remain untouched and are not pooled into this new cohort.

```sh
RNIS_INFLECTION_SOURCE=/path/to/InflectionSort python -m benchmarks.inflection_comparison --run --directory /tmp/inflection-comparison
python -m benchmarks.inflection_comparison --write
python -m benchmarks.inflection_comparison --check
```

`--run --resume` reuses complete records only with identical configuration, source and runtime metadata. Set RNIS_NODE to an explicit Node >=20 executable. Fresh reproduction requires the upstream checkout at the pinned commit; ordinary pytest never downloads it. Audits verify Python source, the explicit JS adapter hash, source lock, regenerated inputs and output checksums; they cannot authenticate clock readings. Original-source parity is mandatory in the dedicated CI job.

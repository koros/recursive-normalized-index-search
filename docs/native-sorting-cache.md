# Native sorting cache simulation

Linux GCC/Valgrind Callgrind in the existing local research container. These are simulated cache events, not measured Apple M1 cache misses or wall-clock results. One 10,000-record uniform input (seed 42), no warmup, cold simulated caches, one profile per algorithm. Instrumentation surrounds only sorting, including output copy/allocation; parsing, oracle construction and validation are excluded. Auto-vectorization is disabled.

Model: 32 KiB 8-way L1 instruction/data caches, 8 MiB 16-way last-level cache, 64-byte lines. CPU instruction set, compiler and standard library differ from the native macOS timing study. Allocator paths are included; this experiment cannot isolate layout effects or establish hardware cache speedups.

| Algorithm | Instructions | Data reads | L1 data read misses | L1 data write misses |
| --- | ---: | ---: | ---: | ---: |
| rnis_hybrid | 2973606 | 603540 | 34909 | 20706 |
| merge | 3187660 | 547586 | 40084 | 40043 |
| radix | 1754009 | 512629 | 42778 | 27470 |
| std_stable_sort | 1631208 | 558959 | 33898 | 31019 |

Container image: `sha256:c889c15e659eaa7bf963dc3887c987558b51c2c083b54e28b6d353434fedb2c6`. Source revision: `31c35f66a14d9c02ac55156c22b985c18fef6506`. Raw profiles, stderr logs, input and tool versions are archived with SHA-256 checks.

```sh
python -m benchmarks.native_sort_cache --run
python -m benchmarks.native_sort_cache --write
python -m benchmarks.native_sort_cache --check
```

Collection requires the existing `rnis-research:local` Docker image; offline checking requires only Python and Git history.

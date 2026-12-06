# External comparator attribution

External source is fetched into ignored build caches, not vendored here.
`dependencies.json` pins the exact commit, tree and original LICENSE hash.

| Dependency | Pinned commit | Upstream license |
| --- | --- | --- |
| [PGM-index](https://github.com/gvinciguerra/PGM-index) | `c6fcf3d34e55eb0061b01e2f49dfcbdb711f1407` | Apache-2.0 |
| [ALEX](https://github.com/microsoft/ALEX) | `4370da6aa8b509fdc9b0d2c49faa0624b0078589` | MIT |

Original LICENSE and copyright headers remain in the upstream caches. Generated
header copies preserve copyright headers. `patches/pgm-sentinel.patch` and
`patches/alex-portability.patch` document local changes; the bitmap shim is in
`compat/x86intrin.h`. See [protocol and adaptation rationale](../docs/native-learned.md).
This attribution does not select a license for RNIS or authorize redistribution
of external binaries without satisfying their licenses.

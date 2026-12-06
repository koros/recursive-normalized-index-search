# Related work: first verified comparison

Checked against the primary sources below on 2026-12-06. This is a focused
architectural comparison, not a systematic literature review or a priority claim.
No published performance numbers are imported into our experimental results.

| Family | Mechanism in the source | Relationship to this repository |
| --- | --- | --- |
| Interpolation search trees (IST) | Multiway indexing with interpolation within nodes and rebuilding for updates. Expected search bounds depend on smooth input distributions and a random update model. | RNIS also partitions recursively using numeric keys, but its fanout, direct bucket routing, and depth fallback differ. The IST analysis does not prove RNIS bounds. |
| Recursive Model Index (RMI) | A hierarchy of trained models routes to increasingly specialized models and predicts an array position, followed by correction search. The paper discusses monotonicity and absent-key correctness. | Adaptive RNIS routes using local monotone bucket models and stores exact counts in leaves/fallbacks. It does not train an RMI or use its position-error bounds. |
| PGM-index | Piecewise linear rank approximation controlled by a maximum error parameter, with recursive indexing of the segments. | Our quantile-anchor piecewise transform has a fixed segment budget and no maximum rank-error guarantee. It is not a PGM implementation. |
| ALEX | Adaptive model hierarchy, gapped data arrays, model-based placement, exponential correction search, and cost-based expansion/splitting. | Our selector minimizes distinct-key collision score in a static tree. It is neither workload-adaptive nor an ALEX cost model; updates are absent. |
| Bucket/distribution sorting | Partitioning numeric data into classes, with local sorting or recursion; performance depends on the distribution and occupancy. | RNIS ordered traversal exposes a strong sorting connection. Our generic recursive distribution-sort reference measures this construction alternative, retaining only a sorted array for lookup. |

## Verified references and locations

1. Kurt Mehlhorn and Athanasios Tsakalidis, **Dynamic Interpolation Search**,
   *Journal of the ACM* 40(3), 621–634, July 1993.
   [Author-hosted paper](https://people.mpi-inf.mpg.de/~mehlhorn/ftp/DynamicInterpolationSearch.pdf).
   Section 2 defines the IST; Section 3 and Theorem 1 state the distributional
   search assumptions. This is the 1993 journal publication, not the earlier
   1985 conference announcement. Do not attach its expected `O(log log n)`
   result to arbitrary integer distributions or this implementation.
2. Tim Kraska, Alex Beutel, Ed H. Chi, Jeffrey Dean, and Neoklis Polyzotis,
   **The Case for Learned Index Structures**, SIGMOD 2018.
   DOI: [10.1145/3183713.3196909](https://doi.org/10.1145/3183713.3196909).
   [Author preprint, v3](https://arxiv.org/html/1712.01208v3), Sections 3.2–3.4.
   Preprint first submitted in 2017; conference year is 2018. RMI is an
   architecture, not one uniquely specified parameter configuration.
3. Paolo Ferragina and Giorgio Vinciguerra, **The PGM-index: a fully-dynamic
   compressed learned index with provable worst-case bounds**, *PVLDB* 13(8),
   1162–1175, 2020. DOI: [10.14778/3389133.3389135](https://doi.org/10.14778/3389133.3389135).
   [Published paper](https://www.vldb.org/pvldb/vol13/p1162-ferragina.pdf), Sections
   2–3. Use this published title; the preprint has a different title.
4. Jialin Ding et al., **ALEX: An Updatable Adaptive Learned Index**, SIGMOD
   2020, 969–984. DOI: [10.1145/3318464.3389711](https://doi.org/10.1145/3318464.3389711).
   [Authors' technical report](https://www.microsoft.com/en-us/research/wp-content/uploads/2020/04/MSRAlexTechnicalReportV2.pdf),
   Sections 3–4. [Official implementation](https://github.com/microsoft/ALEX).
   Compare the supported operations and model/layout costs before using its
   published headline speedups as context.
5. Luc Devroye, **Lecture Notes on Bucket Algorithms**, Birkhäuser, 1986.
   [Author-hosted book](https://luc.devroye.org/BucketBook.pdf), Chapter 1.
   This supplies the occupancy/distribution-analysis context; it does not prove
   that arbitrary recursive normalized partitions have linear construction time.
6. Karl-Dietrich Neubert, **The Flashsort1 Algorithm**, *Dr. Dobb's Journal*,
   February 1998. [Author-hosted algorithm page](https://www.neubert.net/FSOIntro.html)
   and [article/code](https://www.neubert.net/Flapaper/9802n.htm).
   Classification and local ordering are relevant precedents. Our reference is
   an allocating recursive bucket sort, not Flashsort's in-place permutation.
   The author's overview explicitly mentions recursion or a conventional local
   sort. No unconditional linear-time claim is transferred here.

## Empirical comparison boundary

This milestone runs the unchanged RNIS baseline, four fixed experimental
mappings, an adaptive selector, generic recursive distribution sort, Python
binary/interpolation search, and labeled native-backed `bisect`/`set` references.
**No measured IST, PGM, RMI, or ALEX result is present.** The table above is an
architectural comparison only. A simplified surrogate must not receive those
algorithm names in plots.

For a defensible native head-to-head study (milestone 5): pin upstream commits
and compilers, implement native RNIS first, use the same key width and duplicate
policy, separate array storage from index overhead, include training/build cost,
and validate absent keys and lower-bound semantics. ALEX update experiments must
be separate from static membership experiments. PGM's error budget and RMI's
architecture/training settings must be recorded. Arbitrary-precision Python
adversaries require a separately labeled fixed-width dataset for native code.

The literature already contains recursive model routing, distribution-sensitive
search, and numeric bucketing. The current evidence supports investigation of
tradeoffs, not a claim that this combination is new. The [research report](research-report.md) adds original interpolation-search and
learned-index benchmarking sources and synthesizes the current evidence. An
exhaustive priority review remains open; the scoped review does not establish
novelty.

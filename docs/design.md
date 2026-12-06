# Baseline design
For a node with distinct integer keys, allocate B=max(2,ceil(alpha*m)) capped at max_buckets, where m is the distinct key count. Map x to min(B-1, floor(B*(x-lo)/(hi-lo))). Reject out-of-range queries before mapping. Exact integer arithmetic avoids floating point errors. Recursively partition collisions using local bounds. Identical keys are aggregated using Counter before construction; this is a deliberate baseline choice and introduces hash-based preprocessing. Measure it in build time; later compare a hash-free builder.

Each nontrivial node separates its minimum and maximum, so children have strictly fewer distinct keys. Depth is capped (default 32); remaining collisions become sorted tuples with binary lookup. Ordered traversal follows monotonic bucket order. Range traversal currently scans child slots at intersecting nodes, not optimal. Search returns (multiplicity, bucket steps); steps exclude fallback comparisons and are not comparable to binary-search comparison counts.

Let N be input records, n distinct keys, H actual populated depth, and S total
allocated slots. Under unit-cost arithmetic and a linear-space hash counter with
expected constant-time operations, partition work is O(n*H + S), fallback sorting
is at most O(n log(n+1)), and counting is conditionally expected O(N). Permanent
storage is O(n+S), with H <= min(max_depth,n-1) for nonempty trees and
S <= max_buckets*(n-1). The cap limits each node, not total bytes. Arbitrary-width
integer arithmetic and adversarial hashing do not have these constant-cost
guarantees. See [the research report](research-report.md) for proof arguments,
a worst-case chain, peak-workspace bounds, and ordered-query costs. Static index
only; update semantics remain a separate design.

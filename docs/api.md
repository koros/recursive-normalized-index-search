# Public API and invariants

`from rnis import RNIS` constructs a static integer multiset index. No insertion
or deletion API is provided. Treat configuration and `root` as read-only after
construction. Internal node classes are implementation details.

## Construction

`RNIS(values, alpha=1.0, max_depth=32, max_buckets=65536)` consumes an iterable
once and aggregates duplicate keys. Keys must have exact Python type `int`;
booleans, floats, and integer subclasses are rejected with `TypeError`.
Arbitrarily large positive and negative integer keys are supported.

`alpha` must be a positive finite built-in `int` or `float` representable for
`math.isfinite`. `max_depth` must be an exact integer in [0, 128], and
`max_buckets` an exact integer at least 2. Invalid configuration raises
`ValueError`, including on empty inputs. A large bucket cap can consume large
amounts of memory; it is not a total allocation limit.

## Queries

- `count(key)` returns multiplicity, or zero when absent.
- `search(key)` returns `(multiplicity, bucket_steps)`. Each descent through a
  bucket increments steps; fallback binary-search comparisons are excluded.
- `items(lo=None, hi=None)` yields distinct `(key, count)` pairs in ascending
  order, with inclusive bounds. `None` means unbounded; reversed bounds yield
  nothing. Other bounds must be exact integers. Validation happens when this
  generator is iterated, including for empty indexes.
- `stats()` returns a fresh dictionary: `nodes` (partition nodes), `slots`
  (allocated child slots), `empty` (empty child slots), `leaves` (single-key
  leaves), `fallbacks` (sorted terminal arrays), and `depth` (maximum populated
  node depth, with root depth zero). Empty indexes report all zeros.
- `RNIS.index(key, lo, hi, b)` exposes the baseline mapping helper. Callers must
  supply integers with `lo < hi`, `lo <= key <= hi`, and positive `b`. It does
  not validate these preconditions; normal queries check node bounds first.

## Structural invariants

The original mapping remains `min(B - 1, (key - lo) * B // (hi - lo))`, with
`B = max(2, ceil(min(max_buckets, alpha * distinct_count)))`. Exact integer
arithmetic preserves monotonicity even for huge keys. Duplicate keys share one
terminal count. Each partition separates its minimum and maximum, so each
populated child has fewer distinct keys. Construction stops at `max_depth`
and stores remaining pairs as sorted keys and corresponding counts. Traversal
therefore yields the same ordered pairs as `sorted(Counter(values).items())`.

## Hardening compatibility changes

Relative to baseline commit `2182789`, configuration validation now rejects
boolean and fractional depth/cap values, unsupported alpha types, and alpha
values too large for finite conversion, consistently with `ValueError`.
Previously some were accepted or raised incidental exceptions. Range bounds
now consistently reject non-integers with `TypeError`; floats and booleans
previously participated in comparisons. Valid integer queries and the baseline
mapping are unchanged. No performance or novelty claims follow from these tests.

## Opt-in ordered API

`rnis.ordered.OrderedRNIS` and `OrderedAdaptiveRNIS` provide pruned `items`,
strict/inclusive predecessor and successor, and range-visit diagnostics. They
add metadata and construction cost while retaining the underlying tree and
membership behavior. See [ordered operations](ordered-operations.md) for return
values, validation, and costs. The separate
[`BufferedRNIS` API](buffered-operations.md) adds updates and explicit synchronous
rebuilds while preserving the static classes. Automatic/background rebuild
policies remain a [design proposal](update-design.md).

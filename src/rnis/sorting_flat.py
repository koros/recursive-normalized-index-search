"""Opt-in stable histogram/prefix/scatter sorting with baseline routing."""

from math import ceil
from typing import Callable, Iterable, TypeVar, cast

from .sorting import SortConfig, SortLimitError, SortMetrics, _fallback

T = TypeVar("T")


def rnis_sort_flat(
    values: Iterable[T],
    *,
    key: Callable[[T], int] | None = None,
    config: SortConfig | None = None,
    metrics: SortMetrics | None = None,
) -> list[T]:
    """Sort a private contiguous working list with reusable scatter buffers.

    Routing, stable ties, terminal decisions and logical bucket budgets match
    rnis_sort. Each partition evaluates its index twice (histogram + scatter).
    max_bucket_slots counts logical buckets, not list headers or process bytes.
    """
    if config is None:
        config = SortConfig()
    if not isinstance(config, SortConfig):
        raise TypeError("config must be SortConfig")
    if key is not None and not callable(key):
        raise TypeError("key must be callable or None")
    if metrics is not None:
        if not isinstance(metrics, SortMetrics):
            raise TypeError("metrics must be SortMetrics")
        metrics.__dict__.update(SortMetrics().__dict__)
    records: list[T] = []
    cached: list[int] = []
    for value in values:
        if len(records) >= config.max_items:
            if metrics is not None:
                metrics.limit_reason = "max_items"
            raise SortLimitError("Input exceeds max_items")
        if metrics is not None:
            metrics.key_evaluations += key is not None
        k = value if key is None else key(value)
        if type(k) is not int:
            raise TypeError("Exact integer sorting keys required")
        records.append(value)
        if key is not None:
            cached.append(k)
        if metrics is not None:
            metrics.input_items += 1
    # Integer mode aliases keys/records: no duplicate tuples or key vector.
    keys = cast(list[int], records) if key is None else cached
    scratch: list[T] | None = None
    scratch_keys: list[int] | None = None
    stack = [(0, len(records), 0)]
    slots = 0
    while stack:
        start, stop, depth = stack.pop()
        size = stop - start
        if metrics is not None:
            metrics.max_depth = max(metrics.max_depth, depth)
        if size < 2:
            if metrics is not None:
                metrics.terminal_partitions += 1
                metrics.weighted_terminal_depth += size * depth
            continue
        local_keys = keys[start:stop]
        lo, hi = min(local_keys), max(local_keys)
        terminal = lo == hi
        reason = None
        buckets = 0
        if not terminal:
            if depth >= config.max_depth:
                reason = "max_depth"
            elif config.variant == "hybrid" and size <= config.min_partition_size:
                reason = "small_partition"
            else:
                buckets = max(2, ceil(min(config.max_buckets, config.alpha * size)))
                if slots + buckets > config.max_bucket_slots:
                    reason = "bucket_budget"
        if reason is not None and config.variant == "baseline":
            if metrics is not None:
                metrics.limit_reason = reason
            raise SortLimitError(f"Baseline sorting guard: {reason}")
        if terminal or reason is not None:
            if reason is not None:
                if key is None:
                    if config.fallback == "timsort":
                        records[start:stop] = cast(list[T], sorted(keys[start:stop]))
                    else:
                        # Keys alias records here; move strictly greater keys.
                        for i in range(start + 1, stop):
                            value, k, j = records[i], keys[i], i
                            while j > start and k < keys[j - 1]:
                                records[j] = records[j - 1]
                                j -= 1
                            records[j] = value
                else:
                    pairs = _fallback(
                        list(zip(local_keys, records[start:stop])), config.fallback
                    )
                    records[start:stop] = [v for _, v in pairs]
                    keys[start:stop] = [k for k, _ in pairs]
                if metrics is not None:
                    metrics.fallback_partitions += 1
                    metrics.fallback_items += size
                    metrics.fallback_reasons[reason] = (
                        metrics.fallback_reasons.get(reason, 0) + 1
                    )
            if metrics is not None:
                metrics.terminal_partitions += 1
                metrics.weighted_terminal_depth += size * depth
            del local_keys
            continue
        if scratch is None:
            # Every destination is written before its region is read/copied.
            scratch = cast(list[T], [None] * len(records))
            scratch_keys = (
                cast(list[int], scratch) if key is None else [0] * len(records)
            )
        cursors = [0] * buckets
        span = hi - lo
        for k in local_keys:
            position = (k - lo) * buckets // span
            if position == buckets:
                position -= 1
            cursors[position] += 1
        occupied = sum(c > 0 for c in cursors) if metrics is not None else 0
        offset = start
        for b in range(buckets):
            count = cursors[b]
            cursors[b] = offset
            offset += count
        for i, k in enumerate(local_keys, start):
            position = (k - lo) * buckets // span
            if position == buckets:
                position -= 1
            destination = cursors[position]
            scratch[destination] = records[i]
            if key is not None:
                assert scratch_keys is not None
                scratch_keys[destination] = k
            cursors[position] += 1
        records[start:stop] = scratch[start:stop]
        if key is not None:
            assert scratch_keys is not None
            keys[start:stop] = scratch_keys[start:stop]
        slots += buckets
        if metrics is not None:
            metrics.partition_count += 1
            metrics.index_calculations += 2 * size
            metrics.allocated_bucket_slots += buckets
            metrics.occupied_buckets += occupied
            metrics.empty_buckets += buckets - occupied
            metrics.collision_items += size - occupied
        # Cursors now hold sorted bucket ends; process nontrivial regions in DFS.
        for b in range(buckets - 1, -1, -1):
            a = start if b == 0 else cursors[b - 1]
            z = cursors[b]
            if z - a == 1:
                if metrics is not None:
                    metrics.max_depth = max(metrics.max_depth, depth + 1)
                    metrics.terminal_partitions += 1
                    metrics.weighted_terminal_depth += depth + 1
            elif z > a:
                stack.append((a, z, depth + 1))
        del local_keys, cursors
    if metrics is not None:
        metrics.completed = True
    return records

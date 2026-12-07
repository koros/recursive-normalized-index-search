"""Stable standalone recursive distribution sorting; no search-index changes."""

from dataclasses import dataclass, field
from math import ceil, isfinite
from operator import itemgetter
from typing import Callable, Iterable, Literal, TypeVar

T = TypeVar("T")


class SortLimitError(RuntimeError):
    """A pure baseline sort exceeded a guard, or input exceeded max_items."""


@dataclass(frozen=True)
class SortConfig:
    variant: Literal["baseline", "hybrid"] = "hybrid"
    alpha: float = 1.0
    max_depth: int = 32
    min_partition_size: int = 32
    max_buckets: int = 65536
    max_bucket_slots: int = 1_000_000
    max_items: int = 1_000_000
    fallback: Literal["timsort", "insertion"] = "timsort"

    def __post_init__(self) -> None:
        try:
            valid_alpha = (
                type(self.alpha) in (int, float)
                and isfinite(self.alpha)
                and self.alpha > 0
            )
        except OverflowError:
            valid_alpha = False
        if (
            not valid_alpha
            or self.variant not in ("baseline", "hybrid")
            or self.fallback not in ("timsort", "insertion")
        ):
            raise ValueError("Invalid sorting variant, alpha or fallback")
        for name, minimum in [
            ("max_depth", 0),
            ("min_partition_size", 0),
            ("max_buckets", 2),
            ("max_bucket_slots", 0),
            ("max_items", 0),
        ]:
            value = getattr(self, name)
            if type(value) is not int or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")


@dataclass
class SortMetrics:
    input_items: int = 0
    key_evaluations: int = 0
    partition_count: int = 0
    index_calculations: int = 0
    allocated_bucket_slots: int = 0
    occupied_buckets: int = 0
    empty_buckets: int = 0
    collision_items: int = 0
    max_depth: int = 0
    terminal_partitions: int = 0
    weighted_terminal_depth: int = 0
    fallback_partitions: int = 0
    fallback_items: int = 0
    fallback_reasons: dict[str, int] = field(default_factory=dict)
    completed: bool = False
    limit_reason: str | None = None


def _fallback(part: list[tuple[int, T]], method: str) -> list[tuple[int, T]]:
    if method == "timsort":
        return sorted(part, key=itemgetter(0))
    # Stable insertion: move strictly greater keys, never equal-key records.
    for i in range(1, len(part)):
        value, j = part[i], i
        while j and value[0] < part[j - 1][0]:
            part[j] = part[j - 1]
            j -= 1
        part[j] = value
    return part


def rnis_sort(
    values: Iterable[T],
    *,
    key: Callable[[T], int] | None = None,
    config: SortConfig | None = None,
    metrics: SortMetrics | None = None,
) -> list[T]:
    """Return stable ascending records by exact integer keys; never mutate input.

    Baseline uses only mathematical partitions and raises at a depth/bucket
    guard. Hybrid uses the chosen stable local fallback at guards or small
    partitions. max_bucket_slots bounds cumulative bucket headers, not RSS.
    A supplied metrics object is reset at call entry after argument validation.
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
    decorated: list[tuple[int, T]] = []
    for value in values:
        if len(decorated) >= config.max_items:
            if metrics is not None:
                metrics.limit_reason = "max_items"
            raise SortLimitError("Input exceeds max_items")
        if metrics is not None:
            metrics.key_evaluations += key is not None
        k = value if key is None else key(value)
        if type(k) is not int:
            raise TypeError("Exact integer sorting keys required")
        decorated.append((k, value))
        if metrics is not None:
            metrics.input_items += 1
    stack = [(decorated, 0)]
    del decorated
    output: list[T] = []
    slots = 0
    while stack:
        part, depth = stack.pop()
        if metrics is not None:
            metrics.max_depth = max(metrics.max_depth, depth)
        size = len(part)
        lo = min((k for k, _ in part), default=0)
        hi = max((k for k, _ in part), default=0)
        terminal = size < 2 or lo == hi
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
                part = _fallback(part, config.fallback)
                if metrics is not None:
                    metrics.fallback_partitions += 1
                    metrics.fallback_items += size
                    metrics.fallback_reasons[reason] = (
                        metrics.fallback_reasons.get(reason, 0) + 1
                    )
            output.extend(value for _, value in part)
            if metrics is not None:
                metrics.terminal_partitions += 1
                metrics.weighted_terminal_depth += size * depth
            continue
        groups: list[list[tuple[int, T]]] = [[] for _ in range(buckets)]
        for item in part:
            position = min(buckets - 1, (item[0] - lo) * buckets // (hi - lo))
            groups[position].append(item)
        slots += buckets
        if metrics is not None:
            occupied = sum(bool(group) for group in groups)
            metrics.partition_count += 1
            metrics.index_calculations += size
            metrics.allocated_bucket_slots += buckets
            metrics.occupied_buckets += occupied
            metrics.empty_buckets += buckets - occupied
            metrics.collision_items += size - occupied
        # DFS in increasing bucket order; no comparisons/merge across buckets.
        stack.extend((group, depth + 1) for group in reversed(groups) if group)
        del part, groups
    if metrics is not None:
        metrics.completed = True
    return output

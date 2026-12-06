"""Experimental monotone mappings. The public baseline RNIS is unchanged."""

from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass
from math import ceil, isqrt
from time import perf_counter_ns

from . import RNIS, Fallback, Leaf, Node

KINDS = ("linear", "log", "sqrt", "piecewise")
POLICIES = (*KINDS, "adaptive")
SCALE = 1 << 32


def log_coordinate(offset):
    """Quantized piecewise-linear log2(1+offset), without float conversion."""
    value = offset + 1
    exponent = value.bit_length() - 1
    return exponent * SCALE + ((value - (1 << exponent)) * SCALE >> exponent)


@dataclass(frozen=True)
class Mapping:
    kind: str
    lo: int
    hi: int
    buckets: int
    anchors: tuple = ()
    ranks: tuple = ()
    log_span: int = 0

    @classmethod
    def fit(cls, kind, ordered_keys, buckets, segments=8):
        """Internal fitter: distinct sorted keys, >=2 keys, buckets>=2."""
        lo, hi = ordered_keys[0], ordered_keys[-1]
        if kind == "piecewise":
            m = len(ordered_keys)
            segments = min(segments, m - 1)
            ranks = tuple(i * (m - 1) // segments for i in range(segments + 1))
            return cls(
                kind, lo, hi, buckets, tuple(ordered_keys[r] for r in ranks), ranks
            )
        if kind not in KINDS:
            raise ValueError("Unknown mapping")
        return cls(
            kind,
            lo,
            hi,
            buckets,
            log_span=log_coordinate(hi - lo) if kind == "log" else 0,
        )

    def bucket(self, key):
        if key <= self.lo:
            return 0
        if key >= self.hi:
            return self.buckets - 1
        delta, span, b = key - self.lo, self.hi - self.lo, self.buckets
        if self.kind == "linear":
            return min(b - 1, delta * b // span)
        if self.kind == "sqrt":
            return min(b - 1, isqrt(delta * b * b // span))
        if self.kind == "log":
            return min(b - 1, log_coordinate(delta) * b // self.log_span)
        i = bisect_right(self.anchors, key) - 1
        width = self.anchors[i + 1] - self.anchors[i]
        numerator = self.ranks[i] * width + (key - self.anchors[i]) * (
            self.ranks[i + 1] - self.ranks[i]
        )
        return min(b - 1, numerator * b // (self.ranks[-1] * width))


@dataclass(frozen=True)
class ModelNode(Node):
    model: Mapping


class AdaptiveRNIS(RNIS):
    """Static experimental index with fixed or per-node selected mappings."""

    def __init__(
        self,
        values,
        alpha=1.0,
        max_depth=32,
        max_buckets=65536,
        *,
        policy="adaptive",
        segments=8,
        profile=False,
    ):
        if (
            policy not in POLICIES
            or type(segments) is not int
            or not 1 <= segments <= 128
        ):
            raise ValueError("Invalid experimental configuration")
        self.policy, self.segments, self.profile = policy, segments, profile
        self._evaluations = 0
        self._selection_ns = 0
        super().__init__(values, alpha, max_depth, max_buckets)

    def _choose_model(self, pairs, lo, hi, buckets):
        candidates = KINDS if self.policy == "adaptive" else (self.policy,)
        # Only the piecewise candidate requires sorting; include that work in selection.
        ordered = sorted(k for k, _ in pairs) if "piecewise" in candidates else [lo, hi]
        best = None
        for kind in candidates:
            model = Mapping.fit(kind, ordered, buckets, self.segments)
            assignments = [model.bucket(k) for k, _ in pairs]
            self._evaluations += len(pairs)
            counts = Counter(assignments)
            score = sum(count * count for count in counts.values())
            # Stable tie break prefers cheaper/simple candidates by KINDS order.
            if best is None or score < best[0]:
                best = score, model, assignments
        return best[1], best[2]

    def _build(self, pairs, depth):
        if not pairs:
            return None
        if len(pairs) == 1:
            return Leaf(*pairs[0])
        if depth >= self.max_depth:
            ordered = sorted(pairs)
            return Fallback(tuple(k for k, _ in ordered), tuple(c for _, c in ordered))
        lo, hi = min(k for k, _ in pairs), max(k for k, _ in pairs)
        buckets = max(2, ceil(min(self.max_buckets, self.alpha * len(pairs))))
        if self.profile:
            start = perf_counter_ns()
        model, assignments = self._choose_model(pairs, lo, hi, buckets)
        if self.profile:
            self._selection_ns += perf_counter_ns() - start
        groups = [[] for _ in range(buckets)]
        for pair, slot in zip(pairs, assignments):
            groups[slot].append(pair)
        return ModelNode(
            lo, hi, tuple(self._build(group, depth + 1) for group in groups), model
        )

    def search(self, key):
        if type(key) is not int:
            raise TypeError("Integer keys required")
        node, steps = self.root, 0
        while isinstance(node, ModelNode):
            if not node.lo <= key <= node.hi:
                return 0, steps
            node = node.buckets[node.model.bucket(key)]
            steps += 1
        if isinstance(node, Leaf):
            return (node.count if node.key == key else 0), steps
        if isinstance(node, Fallback):
            i = bisect_left(node.keys, key)
            return (
                node.counts[i] if i < len(node.keys) and node.keys[i] == key else 0
            ), steps
        return 0, steps

    def stats(self):
        result = super().stats()
        models, occupancy = Counter(), Counter()
        anchors = 0

        def walk(node):
            nonlocal anchors
            if isinstance(node, Leaf):
                return 1
            if isinstance(node, Fallback):
                return len(node.keys)
            if node is None:
                return 0
            models[node.model.kind] += 1
            anchors += len(node.model.anchors)
            loads = [walk(child) for child in node.buckets]
            occupancy.update(loads)
            return sum(loads)

        walk(self.root)
        result.update(
            models=dict(models),
            bucket_occupancy_histogram=dict(sorted(occupancy.items())),
            max_bucket_distinct=max(occupancy, default=0),
            occupied_slot_fraction=(result["slots"] - result["empty"]) / result["slots"]
            if result["slots"]
            else 0,
            model_anchor_count=anchors,
            build_model_evaluations=self._evaluations,
            model_selection_ns=self._selection_ns if self.profile else None,
        )
        return result

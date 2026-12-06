from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass
from math import ceil, isfinite


@dataclass(frozen=True)
class Leaf:
    key: int
    count: int


@dataclass(frozen=True)
class Fallback:
    keys: tuple
    counts: tuple


@dataclass(frozen=True)
class Node:
    lo: int
    hi: int
    buckets: tuple


class RNIS:
    """Static integer multiset index with bounded recursive partitioning."""

    def __init__(self, values, alpha=1.0, max_depth=32, max_buckets=65536):
        try:
            valid_alpha = type(alpha) in (int, float) and isfinite(alpha) and alpha > 0
        except OverflowError:
            valid_alpha = False
        if (
            not valid_alpha
            or type(max_depth) is not int
            or not 0 <= max_depth <= 128
            or type(max_buckets) is not int
            or max_buckets < 2
        ):
            raise ValueError("Invalid configuration")
        counts = Counter()
        for key in values:
            if type(key) is not int:
                raise TypeError("Integer keys required")
            counts[key] += 1
        self.alpha, self.max_depth, self.max_buckets = alpha, max_depth, max_buckets
        self.root = self._build(list(counts.items()), 0)

    @staticmethod
    def index(key, lo, hi, b):
        return min(b - 1, (key - lo) * b // (hi - lo))

    def _build(self, pairs, depth):
        if not pairs:
            return None
        if len(pairs) == 1:
            return Leaf(*pairs[0])
        if depth >= self.max_depth:
            ordered = sorted(pairs)
            return Fallback(tuple(k for k, c in ordered), tuple(c for k, c in ordered))
        lo = min(k for k, c in pairs)
        hi = max(k for k, c in pairs)
        b = max(2, ceil(min(self.max_buckets, self.alpha * len(pairs))))
        groups = [[] for _ in range(b)]
        for k, c in pairs:
            groups[self.index(k, lo, hi, b)].append((k, c))
        return Node(lo, hi, tuple(self._build(g, depth + 1) for g in groups))

    def search(self, key):
        if type(key) is not int:
            raise TypeError("Integer keys required")
        node, steps = self.root, 0
        while isinstance(node, Node):
            if not node.lo <= key <= node.hi:
                return 0, steps
            node = node.buckets[self.index(key, node.lo, node.hi, len(node.buckets))]
            steps += 1
        if isinstance(node, Leaf):
            return (node.count if node.key == key else 0), steps
        if isinstance(node, Fallback):
            i = bisect_left(node.keys, key)
            return (
                node.counts[i] if i < len(node.keys) and node.keys[i] == key else 0
            ), steps
        return 0, steps

    def count(self, key):
        return self.search(key)[0]

    def items(self, lo=None, hi=None):
        for bound in (lo, hi):
            if bound is not None and type(bound) is not int:
                raise TypeError("Integer bounds required")

        def walk(node):
            if isinstance(node, Leaf):
                if (lo is None or node.key >= lo) and (hi is None or node.key <= hi):
                    yield node.key, node.count
            elif isinstance(node, Fallback):
                a = 0 if lo is None else bisect_left(node.keys, lo)
                b = len(node.keys) if hi is None else bisect_right(node.keys, hi)
                yield from zip(node.keys[a:b], node.counts[a:b])
            elif isinstance(node, Node):
                if (lo is not None and lo > node.hi) or (
                    hi is not None and hi < node.lo
                ):
                    return
                for child in node.buckets:
                    yield from walk(child)

        yield from walk(self.root)

    def stats(self):
        result = dict(nodes=0, slots=0, empty=0, leaves=0, fallbacks=0, depth=0)

        def walk(node, d):
            if node is None:
                return
            result["depth"] = max(result["depth"], d)
            if isinstance(node, Node):
                result["nodes"] += 1
                result["slots"] += len(node.buckets)
                result["empty"] += sum(c is None for c in node.buckets)
                for c in node.buckets:
                    walk(c, d + 1)
            elif isinstance(node, Leaf):
                result["leaves"] += 1
            else:
                result["fallbacks"] += 1

        walk(self.root, 0)
        return result

"""Opt-in ordered queries over unchanged static baseline/experimental trees."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from . import RNIS, Fallback, Leaf, Node
from .experimental import AdaptiveRNIS


@dataclass(frozen=True)
class _Routing:
    children: tuple
    minima: tuple
    maxima: tuple


def _bounds(node):
    if isinstance(node, Leaf):
        return node.key, node.key
    if isinstance(node, Fallback):
        return node.keys[0], node.keys[-1]
    return node.lo, node.hi


class _OrderedQueries:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._routes = {}

        def prepare(node):
            if not isinstance(node, Node):
                return
            children = tuple(child for child in node.buckets if child is not None)
            bounds = [_bounds(child) for child in children]
            self._routes[id(node)] = _Routing(
                children, tuple(lo for lo, _ in bounds), tuple(hi for _, hi in bounds)
            )
            for child in children:
                prepare(child)

        prepare(self.root)

    def items(self, lo=None, hi=None):
        """Yield distinct (key, count) pairs in the inclusive interval."""
        yield from self._range(lo, hi, None)

    def range_diagnostics(self, lo=None, hi=None):
        """Consume a range query, counting visits without retaining its output."""
        metrics = dict(
            visited_nodes=0, examined_children=0, yielded_items=0, fallback_bisects=0
        )
        for _ in self._range(lo, hi, metrics):
            metrics["yielded_items"] += 1
        return metrics

    def _range(self, lo, hi, metrics):
        for bound in (lo, hi):
            if bound is not None and type(bound) is not int:
                raise TypeError("Integer bounds required")
        if lo is not None and hi is not None and lo > hi:
            return

        def walk(node):
            if node is None:
                return
            if metrics is not None:
                metrics["visited_nodes"] += 1
            if isinstance(node, Leaf):
                if (lo is None or node.key >= lo) and (hi is None or node.key <= hi):
                    yield node.key, node.count
            elif isinstance(node, Fallback):
                start = 0 if lo is None else bisect_left(node.keys, lo)
                stop = len(node.keys) if hi is None else bisect_right(node.keys, hi)
                if metrics is not None:
                    metrics["fallback_bisects"] += (lo is not None) + (hi is not None)
                for i in range(start, stop):
                    yield node.keys[i], node.counts[i]
            else:
                route = self._routes[id(node)]
                start = 0 if lo is None else bisect_left(route.maxima, lo)
                stop = (
                    len(route.children)
                    if hi is None
                    else bisect_right(route.minima, hi)
                )
                for i in range(start, stop):
                    if metrics is not None:
                        metrics["examined_children"] += 1
                    yield from walk(route.children[i])

        yield from walk(self.root)

    def predecessor(self, key, *, inclusive=False):
        """Return (largest key < query, count), or None; inclusive allows equality."""
        return self._neighbor(key, inclusive, before=True)

    def successor(self, key, *, inclusive=False):
        """Return (smallest key > query, count), or None; inclusive allows equality."""
        return self._neighbor(key, inclusive, before=False)

    def _neighbor(self, key, inclusive, before):
        if type(key) is not int:
            raise TypeError("Integer keys required")
        if type(inclusive) is not bool:
            raise TypeError("inclusive must be a bool")
        node = self.root
        while isinstance(node, Node):
            route = self._routes[id(node)]
            if before:
                choose = bisect_right if inclusive else bisect_left
                pos = choose(route.minima, key) - 1
            else:
                choose = bisect_left if inclusive else bisect_right
                pos = choose(route.maxima, key)
            if not 0 <= pos < len(route.children):
                return None
            node = route.children[pos]
        if isinstance(node, Fallback):
            if before:
                pos = (bisect_right if inclusive else bisect_left)(node.keys, key) - 1
            else:
                pos = (bisect_left if inclusive else bisect_right)(node.keys, key)
            if 0 <= pos < len(node.keys):
                return node.keys[pos], node.counts[pos]
        elif isinstance(node, Leaf):
            if (node.key < key if before else node.key > key) or (
                inclusive and node.key == key
            ):
                return node.key, node.count
        return None

    def stats(self):
        result = super().stats()
        refs = sum(len(route.children) for route in self._routes.values())
        result.update(
            ordered_partitions=len(self._routes),
            ordered_child_refs=refs,
            ordered_bound_refs=2 * refs,
        )
        return result


class OrderedRNIS(_OrderedQueries, RNIS):
    """Baseline construction/membership with extra ordered-query metadata."""


class OrderedAdaptiveRNIS(_OrderedQueries, AdaptiveRNIS):
    """Experimental mappings with the same ordered-query metadata."""

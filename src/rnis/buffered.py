"""Opt-in multiset updates over an immutable ordered baseline and signed delta."""

from bisect import bisect_left, bisect_right
from heapq import merge
from itertools import groupby
from operator import itemgetter
from threading import RLock

from . import RNIS
from .ordered import OrderedRNIS, _OrderedQueries


class _CountBuilder(RNIS):
    """Reuse baseline routing on validated sorted pairs, without copy expansion."""

    def __init__(self, pairs, **config):
        super().__init__((), **config)
        previous = None
        validated = []
        for key, count in pairs:
            if type(key) is not int or type(count) is not int or count <= 0:
                raise ValueError("Exact integer keys and positive counts required")
            if previous is not None and key <= previous:
                raise ValueError("Count pairs must have unique ascending keys")
            validated.append((key, count))
            previous = key
        self.root = self._build(validated, 0)


class _CountSnapshot(_OrderedQueries, _CountBuilder):
    """Private weighted builder with the existing ordered metadata preparation."""


def _merged(base, overlay):
    by_key = itemgetter(0)
    for key, pairs in groupby(merge(base, overlay, key=by_key), key=by_key):
        count = sum(count for _, count in pairs)
        if count > 0:
            yield key, count


def _key(key):
    if type(key) is not int:
        raise TypeError("Integer keys required")


class BufferedRNIS:
    """Single-lock buffered multiset; explicit synchronous rebuilds only.

    Ordered iterators capture state when items() is called. Other operations
    hold the lock through completion, including candidate build/publication.
    """

    def __init__(self, values=(), alpha=1.0, max_depth=32, max_buckets=65536):
        self._base = OrderedRNIS(values, alpha, max_depth, max_buckets)
        self._config = dict(alpha=alpha, max_depth=max_depth, max_buckets=max_buckets)
        self._base_distinct = sum(1 for _ in self._base.items())
        self._delta = {}
        self._sorted_delta = ()
        self._generation = 0
        self._lock = RLock()

    @property
    def generation(self):
        with self._lock:
            return self._generation

    def count(self, key):
        _key(key)
        with self._lock:
            return self._base.count(key) + self._delta.get(key, 0)

    def insert(self, key, count=1):
        """Add positive copies and return the new visible count."""
        return self._edit(key, count, 1)

    def delete(self, key, count=1):
        """Remove exactly count copies; insufficient copies raise KeyError."""
        return self._edit(key, count, -1)

    def _edit(self, key, count, sign):
        _key(key)
        if type(count) is not int or count <= 0:
            raise ValueError("count must be a positive exact integer")
        with self._lock:
            old = self._delta.get(key, 0)
            updated = old + sign * count
            visible = self._base.count(key) + updated
            if visible < 0:
                raise KeyError(key)
            generation = self._generation + 1
            if updated:
                self._delta[key] = updated
            else:
                del self._delta[key]
            if (old == 0) != (updated == 0):
                self._sorted_delta = None
            self._generation = generation
            return visible

    def _delta_keys(self):
        if self._sorted_delta is None:
            self._sorted_delta = tuple(sorted(self._delta))
        return self._sorted_delta

    def items(self, lo=None, hi=None):
        """Capture an iterator over distinct pairs in the inclusive interval."""
        for bound in (lo, hi):
            if bound is not None:
                _key(bound)
        if lo is not None and hi is not None and lo > hi:
            return iter(())
        with self._lock:
            base = self._base
            keys = self._delta_keys()
            start = 0 if lo is None else bisect_left(keys, lo)
            stop = len(keys) if hi is None else bisect_right(keys, hi)
            overlay = tuple((key, self._delta[key]) for key in keys[start:stop])
        return _merged(base.items(lo, hi), overlay)

    def predecessor(self, key, *, inclusive=False):
        """Return the largest visible pair below key (or equal if inclusive)."""
        return self._neighbor(key, inclusive, before=True)

    def successor(self, key, *, inclusive=False):
        """Return the smallest visible pair above key (or equal if inclusive)."""
        return self._neighbor(key, inclusive, before=False)

    def _neighbor(self, key, inclusive, before):
        _key(key)
        if type(inclusive) is not bool:
            raise TypeError("inclusive must be a bool")
        with self._lock:
            neighbor = self._base.predecessor if before else self._base.successor
            candidate = neighbor(key, inclusive=inclusive)
            while candidate is not None:
                value, count = candidate
                count += self._delta.get(value, 0)
                if count:
                    candidate = value, count
                    break
                candidate = neighbor(value)
            keys = self._delta_keys()
            if before:
                pos = (bisect_right if inclusive else bisect_left)(keys, key) - 1
            else:
                pos = (bisect_left if inclusive else bisect_right)(keys, key)
            step = -1 if before else 1
            while 0 <= pos < len(keys):
                value = keys[pos]
                count = self._base.count(value) + self._delta[value]
                if count:
                    if candidate is None or (
                        value > candidate[0] if before else value < candidate[0]
                    ):
                        candidate = value, count
                    break
                pos += step
            return candidate

    def _build_snapshot(self, pairs):
        return _CountSnapshot(pairs, **self._config)

    def rebuild(self):
        """Publish a fresh weighted base atomically; return its generation.

        A zero-delta rebuild is a no-op. Build/validation failure retains the
        previous base, delta, generation and ordered-cache state.
        """
        with self._lock:
            if not self._delta:
                return self._generation
            # Do not warm/change the published cache on a failing build.
            overlay = sorted(self._delta.items())
            pairs = tuple(_merged(self._base.items(), overlay))
            candidate = self._build_snapshot(pairs)
            if tuple(candidate.items()) != pairs:
                raise ValueError("Rebuilt snapshot differs from visible counts")
            (
                self._base,
                self._delta,
                self._sorted_delta,
                self._generation,
                self._base_distinct,
            ) = (candidate, {}, (), self._generation + 1, len(pairs))
            return self._generation

    def stats(self):
        """Return structural state; delta key counts are not byte estimates."""
        with self._lock:
            return dict(
                generation=self._generation,
                base_distinct=self._base_distinct,
                delta_keys=len(self._delta),
                delta_cache_ready=self._sorted_delta is not None,
                base=self._base.stats(),
            )

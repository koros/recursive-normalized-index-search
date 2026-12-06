"""Membership baselines with identical input and query semantics."""

from bisect import bisect_left
from dataclasses import dataclass
from typing import Callable

from rnis import RNIS


def binary_search(keys, key):
    lo, hi = 0, len(keys)
    while lo < hi:
        mid = (lo + hi) // 2
        if keys[mid] < key:
            lo = mid + 1
        else:
            hi = mid
    return lo < len(keys) and keys[lo] == key


def interpolation_search(keys, key):
    lo, hi = 0, len(keys) - 1
    while lo <= hi and keys[lo] <= key <= keys[hi]:
        if keys[lo] == keys[hi]:
            return keys[lo] == key
        pos = lo + (key - keys[lo]) * (hi - lo) // (keys[hi] - keys[lo])
        value = keys[pos]
        if value == key:
            return True
        if value < key:
            lo = pos + 1
        else:
            hi = pos - 1
    return False


def bisect_search(keys, key):
    pos = bisect_left(keys, key)
    return pos < len(keys) and keys[pos] == key


@dataclass(frozen=True)
class Algorithm:
    name: str
    implementation: str
    build: Callable
    lookup: Callable


def algorithms(alpha=1.0, max_depth=32, max_buckets=65536):
    return [
        Algorithm(
            "rnis",
            "Python traversal; Counter preprocessing",
            lambda values: RNIS(values, alpha, max_depth, max_buckets),
            lambda index, key: index.count(key) > 0,
        ),
        Algorithm(
            "binary_python", "Python search; built-in sorting", sorted, binary_search
        ),
        Algorithm(
            "interpolation_python",
            "Python search; built-in sorting",
            sorted,
            interpolation_search,
        ),
        Algorithm(
            "bisect_native", "CPython bisect; built-in sorting", sorted, bisect_search
        ),
        Algorithm(
            "set_native", "CPython hash set", set, lambda index, key: key in index
        ),
    ]

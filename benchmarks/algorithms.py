"""Membership baselines with identical input and query semantics."""

from bisect import bisect_left
from dataclasses import dataclass
from typing import Callable

from rnis import RNIS
from rnis.experimental import POLICIES, AdaptiveRNIS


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


def recursive_distribution_sort(values, max_depth=32, max_buckets=65536):
    """Generic recursive bucket-sort reference, not an implementation of Flashsort."""

    def sort(keys, depth):
        if len(keys) < 2:
            return list(keys)
        lo, hi = min(keys), max(keys)
        if lo == hi:
            return list(keys)
        if depth >= max_depth:
            return sorted(keys)
        buckets = max(2, min(max_buckets, len(keys)))
        groups = [[] for _ in range(buckets)]
        for key in keys:
            groups[RNIS.index(key, lo, hi, buckets)].append(key)
        return [key for group in groups for key in sort(group, depth + 1)]

    return sort(values, 0)


def algorithms(
    alpha=1.0, max_depth=32, max_buckets=65536, *, experimental=False, segments=8
):
    result = [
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

    if experimental:
        result.extend(
            Algorithm(
                f"rnis_{policy}",
                f"Experimental Python {policy} mapping",
                lambda values, policy=policy: AdaptiveRNIS(
                    values,
                    alpha,
                    max_depth,
                    max_buckets,
                    policy=policy,
                    segments=segments,
                ),
                lambda index, key: index.count(key) > 0,
            )
            for policy in POLICIES
        )
        result.append(
            Algorithm(
                "distribution_sort_python",
                "Generic recursive distribution sort; Python binary search",
                lambda values: recursive_distribution_sort(
                    values, max_depth, max_buckets
                ),
                binary_search,
            )
        )
    return result

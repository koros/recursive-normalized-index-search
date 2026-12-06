"""Untimed structural diagnostics for baseline and experimental RNIS."""

from collections import Counter

from rnis import Fallback, Leaf, Node


def occupancy_statistics(index):
    histogram = Counter()

    def walk(node):
        if isinstance(node, Leaf):
            return 1
        if isinstance(node, Fallback):
            return len(node.keys)
        if not isinstance(node, Node):
            return 0
        loads = [walk(child) for child in node.buckets]
        histogram.update(loads)
        return sum(loads)

    walk(index.root)
    slots = sum(histogram.values())
    return dict(
        bucket_occupancy_histogram=dict(sorted(histogram.items())),
        max_bucket_distinct=max(histogram, default=0),
        occupied_slot_fraction=(slots - histogram[0]) / slots if slots else 0,
    )

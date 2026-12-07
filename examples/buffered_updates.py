"""Explicit rebuild and iterator capture without expanding duplicate counts."""

from rnis.buffered import BufferedRNIS

index = BufferedRNIS([1, 1, 8])
index.insert(3, 10**100)
index.delete(1)
snapshot = index.items()
index.rebuild()
index.delete(8)
assert list(snapshot) == [(1, 1), (3, 10**100), (8, 1)]
assert list(index.items()) == [(1, 1), (3, 10**100)]
assert index.predecessor(3) == (1, 1)
assert index.successor(1) == (3, 10**100)
print("Visible pairs:", list(index.items()))
print("Generation:", index.generation)

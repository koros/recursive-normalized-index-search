from collections import Counter
from threading import Event, Thread

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, rule

from rnis.buffered import BufferedRNIS, _CountSnapshot
from rnis.ordered import OrderedRNIS

KEYS = st.one_of(st.integers(-100, 100), st.sampled_from([-(10**1000), 10**1000]))
COUNTS = st.one_of(st.integers(1, 10), st.just(10**100))


def expected_items(counts, lo=None, hi=None):
    return [
        (k, c)
        for k, c in sorted(counts.items())
        if c > 0 and (lo is None or lo <= k) and (hi is None or k <= hi)
    ]


def check_neighbors(index, counts, key):
    for inclusive in (False, True):
        before = [
            (k, c)
            for k, c in expected_items(counts)
            if k < key or (inclusive and k == key)
        ]
        after = [
            (k, c)
            for k, c in expected_items(counts)
            if k > key or (inclusive and k == key)
        ]
        assert index.predecessor(key, inclusive=inclusive) == (
            before[-1] if before else None
        )
        assert index.successor(key, inclusive=inclusive) == (
            after[0] if after else None
        )


class BufferedMachine(RuleBasedStateMachine):
    @initialize(depth=st.sampled_from([0, 1, 32]), buckets=st.sampled_from([2, 16]))
    def start(self, depth, buckets):
        self.index = BufferedRNIS([-5, -5, 0, 8], max_depth=depth, max_buckets=buckets)
        self.reference = Counter([-5, -5, 0, 8])
        self.generation = 0
        self.iterators = []

    @rule(key=KEYS, count=COUNTS)
    def insert(self, key, count):
        self.reference[key] += count
        assert self.index.insert(key, count) == self.reference[key]
        self.generation += 1

    @rule(key=KEYS, count=COUNTS)
    def delete(self, key, count):
        if self.reference[key] < count:
            previous = self.index.stats()
            with pytest.raises(KeyError):
                self.index.delete(key, count)
            assert self.index.stats() == previous
        else:
            self.reference[key] -= count
            assert self.index.delete(key, count) == self.reference[key]
            self.generation += 1

    @rule(data=st.data())
    def delete_present(self, data):
        keys = [key for key, count in self.reference.items() if count]
        if keys:
            key = data.draw(st.sampled_from(keys))
            count = data.draw(st.sampled_from([1, self.reference[key]]))
            self.reference[key] -= count
            assert self.index.delete(key, count) == self.reference[key]
            self.generation += 1

    @rule()
    def rebuild(self):
        changed = bool(self.index.stats()["delta_keys"])
        self.generation += changed
        assert self.index.rebuild() == self.generation
        assert self.index.stats()["delta_keys"] == 0

    @rule(lo=st.one_of(st.none(), KEYS), hi=st.one_of(st.none(), KEYS), key=KEYS)
    def query(self, lo, hi, key):
        assert list(self.index.items(lo, hi)) == expected_items(self.reference, lo, hi)
        check_neighbors(self.index, self.reference, key)

    @rule()
    def capture(self):
        self.iterators.append((self.index.items(), expected_items(self.reference)))

    @invariant()
    def agrees(self):
        assert list(self.index.items()) == expected_items(self.reference)
        for key in [-(10**1000), -5, 0, 8, 10**1000, *self.reference]:
            assert self.index.count(key) == self.reference[key]
        assert self.index.generation == self.generation
        assert all(value != 0 for value in self.index._delta.values())
        assert all(
            self.index._base.count(key) + value >= 0
            for key, value in self.index._delta.items()
        )

    def teardown(self):
        for iterator, expected in self.iterators:
            assert list(iterator) == expected


TestBufferedMachine = BufferedMachine.TestCase
TestBufferedMachine.settings = settings(
    max_examples=40, stateful_step_count=40, deadline=None
)


@settings(max_examples=60, deadline=None)
@given(
    values=st.lists(KEYS, max_size=80),
    depth=st.sampled_from([0, 1, 32]),
    alpha=st.sampled_from([0.25, 1.0, 2.0]),
)
def test_weighted_builder_has_static_parity(values, depth, alpha):
    config = dict(alpha=alpha, max_depth=depth, max_buckets=16)
    weighted = _CountSnapshot(sorted(Counter(values).items()), **config)
    static = OrderedRNIS(values, **config)
    assert weighted.root == static.root
    assert weighted.stats() == static.stats()
    assert list(weighted.items()) == list(static.items())
    for key in [-(10**1000), 0, 10**1000, *values]:
        assert weighted.search(key) == static.search(key)
        check_neighbors(weighted, Counter(values), key)


@pytest.mark.parametrize(
    "pairs", [[(0, 0)], [(True, 1)], [(1, True)], [(1, 2), (1, 3)], [(2, 1), (1, 1)]]
)
def test_weighted_builder_rejects_invalid_pairs(pairs):
    with pytest.raises(ValueError):
        _CountSnapshot(pairs)


@pytest.mark.parametrize("key", [True, 1.0, "1", None])
def test_invalid_keys_leave_state_unchanged(key):
    index = BufferedRNIS([0, 0])
    previous = index.stats()
    for operation in (
        index.count,
        index.insert,
        index.delete,
        index.predecessor,
        index.successor,
    ):
        with pytest.raises(TypeError):
            operation(key)
    if key is not None:
        with pytest.raises(TypeError):
            index.items(key)
        with pytest.raises(TypeError):
            index.items(hi=key)
    assert index.stats() == previous


@pytest.mark.parametrize("count", [True, 0, -1, 1.0, "1", None])
def test_invalid_counts_leave_state_unchanged(count):
    index = BufferedRNIS([0])
    previous = index.stats()
    for operation in (index.insert, index.delete):
        with pytest.raises(ValueError):
            operation(0, count)
    assert index.stats() == previous


@pytest.mark.parametrize(
    "config",
    [
        dict(alpha=True),
        dict(alpha=float("inf")),
        dict(max_depth=-1),
        dict(max_buckets=1),
    ],
)
def test_configuration_validation(config):
    with pytest.raises(ValueError):
        BufferedRNIS(**config)


def test_snapshot_capture_and_no_duplicate_expansion():
    index = BufferedRNIS([-9, 0, 9])
    base = index._base
    copies = 10**1000
    assert index.insert(0, copies) == copies + 1
    assert index.insert(4, copies) == copies
    iterator = index.items()  # Capture before first next().
    partial = index.items(-1, 4)
    index.delete(-9)
    index.delete(9)
    index.delete(0, copies + 1)
    assert index.rebuild() == 6
    assert index._base is not base
    assert list(base.items()) == [(-9, 1), (0, 1), (9, 1)]
    assert list(iterator) == [(-9, 1), (0, copies + 1), (4, copies), (9, 1)]
    assert list(partial) == [(0, copies + 1), (4, copies)]
    assert list(index.items()) == [(4, copies)]
    index.delete(4, copies)
    assert list(index.items()) == []
    index.rebuild()
    assert index.stats()["base_distinct"] == 0
    assert index.predecessor(0) is None
    assert index.successor(0) is None
    assert index.rebuild() == index.generation


def test_cache_cancellation_neighbors_and_validation():
    index = BufferedRNIS([0, 2, 4, 6])
    index.delete(2)
    index.delete(4)
    index.insert(3)
    assert not index.stats()["delta_cache_ready"]
    check_neighbors(index, Counter([0, 3, 6]), 3)
    assert index.stats()["delta_cache_ready"]
    index.insert(3, 2)  # Values change, but key ordering remains valid.
    assert index.stats()["delta_cache_ready"]
    index.delete(3, 3)  # Cancellation removes a delta key.
    assert not index.stats()["delta_cache_ready"]
    assert list(index.items(6, 0)) == []
    check_neighbors(index, Counter([0, 6]), 3)
    index.insert(2)
    assert 2 not in index._delta
    for operation in (index.predecessor, index.successor):
        with pytest.raises(TypeError):
            operation(0, inclusive=1)


@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("failure", ["build", "validation"])
def test_failed_rebuild_retains_every_published_field(monkeypatch, warm, failure):
    index = BufferedRNIS([0, 0, 2])
    index.delete(0)
    index.insert(1, 10**100)
    if warm:
        list(index.items())
    before = (index._base, dict(index._delta), index._sorted_delta, index.stats())

    def faulty(pairs):
        if failure == "build":
            raise MemoryError("Injected build failure")
        return OrderedRNIS([99])

    monkeypatch.setattr(index, "_build_snapshot", faulty)
    with pytest.raises(MemoryError if failure == "build" else ValueError):
        index.rebuild()
    assert index._base is before[0]
    assert (index._delta, index._sorted_delta, index.stats()) == before[1:]
    assert list(index.items()) == [(0, 1), (1, 10**100), (2, 1)]


def test_writer_waiting_for_rebuild_is_not_lost(monkeypatch):
    index = BufferedRNIS([0])
    index.insert(1)
    snapshot = index.items()
    entered, release, attempting = Event(), Event(), Event()
    original = index._build_snapshot
    errors = []

    def blocked(pairs):
        entered.set()
        assert release.wait(10)
        return original(pairs)

    monkeypatch.setattr(index, "_build_snapshot", blocked)

    def rebuild():
        try:
            assert index.rebuild() == 2
        except BaseException as error:
            errors.append(error)

    def write():
        try:
            attempting.set()
            index.insert(2, 3)
        except BaseException as error:
            errors.append(error)

    rebuilder = Thread(target=rebuild, daemon=True)
    writer = Thread(target=write, daemon=True)
    rebuilder.start()
    try:
        assert entered.wait(10)
        writer.start()
        assert attempting.wait(10)
    finally:
        release.set()
        rebuilder.join(10)
        if writer.ident is not None:
            writer.join(10)
    assert not errors
    assert not rebuilder.is_alive() and not writer.is_alive()
    assert index.generation == 3
    assert list(index.items()) == [(0, 1), (1, 1), (2, 3)]
    assert list(snapshot) == [(0, 1), (1, 1)]

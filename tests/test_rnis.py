import random
import unittest
from collections import Counter

from rnis import RNIS


class Tests(unittest.TestCase):
    def test_distributions(self):
        rng = random.Random(42)
        for values in [
            [],
            [8, 1],
            [5] * 20,
            list(range(-100, 100)),
            [2**i for i in range(200)],
            [rng.randrange(-50, 50) for _ in range(1000)],
        ]:
            expected = Counter(values)
            for alpha in [0.25, 1, 2]:
                for depth in [0, 4, 32]:
                    idx = RNIS(values, alpha, max_depth=depth)
                    self.assertEqual(list(idx.items()), sorted(expected.items()))
                    self.assertEqual(
                        list(idx.items(-5, 10)),
                        [(k, v) for k, v in sorted(expected.items()) if -5 <= k <= 10],
                    )
                    for k in set(values) | {-999, 999, 0, 3}:
                        self.assertEqual(idx.count(k), expected[k])

    def test_invalid(self):
        with self.assertRaises(TypeError):
            RNIS([1.5])
        with self.assertRaises(ValueError):
            RNIS([1], alpha=0)

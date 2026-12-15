import unittest

import numpy as np

from recommendation.itemcf import ItemCF
from recommendation.recall import RecallIndex
from test_recommend_itemcf import profile


class RecallTests(unittest.TestCase):
    def setUp(self):
        neighbors = {"seed": (("borrowed", .9), ("gone", .8), ("a", .7), ("b", .6))}
        vectors = {k: np.array([1, 0]) for k in ("seed", "borrowed", "gone", "a", "b")}
        hot = {"borrowed": 50, "gone": 40, "b": 10, "a": 10}
        self.index = RecallIndex(ItemCF(neighbors), vectors, hot)
        self.available = {"a", "b", "borrowed", "zero"}

    def test_each_channel_filters_before_truncation(self):
        result = self.index.recall(profile(seed=1), self.available, {"borrowed"}, depth=2)
        for scores in (result.itemcf, result.semantic, result.popular):
            self.assertEqual(list(scores), ["a", "b"])
        self.assertEqual(result.popular["a"], 10)
        self.assertEqual(self.available, {"a", "b", "borrowed", "zero"})

    def test_cold_reader_and_zero_history_library(self):
        result = self.index.recall(profile(), self.available, {"borrowed"})
        self.assertFalse(result.itemcf or result.semantic)
        self.assertEqual(list(result.popular), ["a", "b", "zero"])
        empty = RecallIndex(ItemCF({}), {}, {})
        self.assertEqual(list(empty.recall(profile(), {"b", "a"}, set()).popular), ["a", "b"])
        self.assertFalse(empty.recall(profile(), {"a"}, {"a"}).popular)
        with self.assertRaises(ValueError):
            empty.recall(profile(), {"a"}, set(), depth=0)

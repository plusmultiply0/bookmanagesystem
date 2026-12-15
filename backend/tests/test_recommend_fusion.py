import unittest

from recommendation.fusion import Weights, fuse
from recommendation.itemcf import ItemCF
from recommendation.recall import Channels, RecallIndex
from test_recommend_itemcf import profile


class FusionTests(unittest.TestCase):
    def test_combine_ranks_once_per_isbn_with_explanation(self):
        channels = Channels({"a": 7, "b": 1}, {"b": .8, "c": .7}, {"d": 10000, "b": 100})
        result = fuse(channels, Weights(1, 2, 1), 10)
        self.assertEqual([r.isbn for r in result], ["b", "c", "a", "d"])
        first = result[0]
        self.assertAlmostEqual(first.score, 2 / 22 + 2 / 21)
        self.assertEqual([(m.channel, m.rank) for m in first.matches],
                         [("semantic", 1), ("itemcf", 2), ("popular", 2)])
        self.assertIn("内容", first.reason)
        self.assertEqual(fuse(channels, Weights(1, 2, 1), 1), [first])

    def test_zero_popularity_only_fills_unused_slots(self):
        channels = Channels({}, {"c": .6}, {"a": 0, "b": 0, "c": 0})
        result = fuse(channels, Weights(1, 1, 100), 3)
        self.assertEqual([r.isbn for r in result], ["c", "a", "b"])
        self.assertEqual(len(result[0].matches), 1)
        self.assertEqual(result[1].score, 0)
        self.assertNotIn("热度", result[1].reason)

    def test_short_pool_and_cold_start(self):
        index = RecallIndex(ItemCF({}), {}, {"b": 3, "a": 1})
        channels = index.recall(profile(), {"a", "b", "c"}, {"a"})
        result = fuse(channels, Weights(), 10)
        self.assertEqual([r.isbn for r in result], ["b", "c"])
        self.assertIn("热度", result[0].reason)
        self.assertFalse(fuse(index.recall(profile(), set(), set()), Weights(), 10))
        with self.assertRaises(ValueError):
            fuse(channels, Weights(), k=0)
        for value in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                Weights(popular=value)

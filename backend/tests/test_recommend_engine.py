import unittest
from datetime import timedelta

import numpy as np

from recommendation.engine import Recommender
from recommendation.profile import Book
from recommendation.signals import ProfileConfig
from test_recommend_signals import END, event


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.books = {c: Book("文学") for c in "abcd"}
        self.books["future"] = Book("科幻", END.date() + timedelta(days=1))
        self.vectors = {c: np.array([1., 0.]) for c in self.books}
        self.rows = [event(1, "borrow", 5, "a"), event(2, "view", 4, "b"),
                     event(3, "borrow", 2, "c", "v"), event(4, "collect", 1, "d", "v")]

    def fit(self, rows, **kwargs):
        return Recommender.fit(self.books, ["u", "v", "cold"], rows, END,
                               self.vectors, ProfileConfig(**kwargs))

    def test_cutoff_blocks_all_routes_and_unregistered_users(self):
        clean = self.fit(self.rows)
        extra = [event(5, "borrow", 0, "d"), event(6, "collect", -1, "b", "v"),
                 event(7, "borrow", 3, "a", "unknown"), event(8, "borrow", 2, "future")]
        mixed = self.fit(reversed(self.rows + extra))
        self.assertEqual(clean.index.itemcf, mixed.index.itemcf)
        self.assertEqual(mixed.index.popularity, {"a": 1, "c": 1})
        pool = set(self.books) | {"missing"}
        self.assertEqual(mixed.recommend("u", pool), clean.recommend("u", pool))
        self.assertEqual({r.isbn for r in mixed.recommend("u", pool)}, {"b", "c", "d"})
        self.assertEqual([r.isbn for r in mixed.recommend("cold", pool)], ["a", "c", "b", "d"])

    def test_default_matches_selected_fusion_and_requested_size(self):
        from recommendation.fusion import Weights, fuse
        model = self.fit(self.rows)
        available = set(self.books)
        expected = fuse(model.channels("u", available), Weights(2, 2, 1), 2)
        self.assertEqual(model.recommend("u", available, k=2), expected)
        self.assertEqual(Weights(), Weights(2, 2, 1))
        with self.assertRaises(ValueError):
            model.recommend("u", available, k=0)

    def test_inventory_refreshed_and_borrow_filter_independent_of_weight(self):
        model = self.fit(self.rows, recommend_weight_borrow=0)
        self.assertFalse(model.recommend("u", {"a"}))
        self.assertEqual([r.isbn for r in model.recommend("u", {"a", "c"})], ["c"])
        self.assertEqual(model.channels("v", {"a", "c"}).popular, {"a": 1})
        with self.assertRaises(ValueError):
            Recommender.fit(self.books, [], [], END.replace(tzinfo=None), {}, ProfileConfig())

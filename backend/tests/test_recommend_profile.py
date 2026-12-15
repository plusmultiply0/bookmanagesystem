import unittest

from recommendation.profile import Book, build_profile
from recommendation.signals import ProfileConfig
from test_recommend_signals import END, event


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.books = {
            "a": Book("技术", author="甲 / 乙"),
            "b": Book(" 技术 ", author="丙"),
            "c": Book("文学", author=" 甲  /  乙 "),
            "d": Book(None, author="  "),
        }
        self.config = ProfileConfig(recommend_half_life_days=None, recommend_recent_days=30)

    def profile(self, rows):
        return build_profile("u", rows, self.books, END, self.config)

    def test_category_and_author_distributions(self):
        result = self.profile([event(1, "borrow", 45), event(2, "view", 30),
                               event(3, "collect", 1, "b"), event(4, "borrow", 2, "c"),
                               event(5, "view", 1, "d"), event(6, "borrow", 1, "deleted")])
        self.assertFalse(result.cold_start)
        self.assertEqual(result.history.book_scores, dict(a=6, b=4, c=5, d=1))
        self.assertEqual(result.history.categories, {"技术": 10 / 15, "文学": 5 / 15})
        self.assertEqual(result.history.authors, {"甲 / 乙": 11 / 15, "丙": 4 / 15})
        self.assertEqual(result.history.evidence, dict(borrow=2, view=2, collect=1))
        self.assertEqual(result.recent.book_scores["a"], 1)
        self.assertEqual(result.recent.evidence["borrow"], 1)
        self.assertEqual(sum(result.recent.categories.values()), 1)

    def test_recent_uses_event_window_and_deterministic_ties(self):
        result = self.profile([event(1, "collect", 31), event(2, "borrow", 1, "c"),
                               event(3, "borrow", 1, "b")])
        self.assertEqual(list(result.history.categories), ["技术", "文学"])
        self.assertEqual(list(result.recent.categories), sorted(["技术", "文学"]))
        self.assertNotIn("a", result.recent.book_scores)

    def test_cold_start_and_dormant_readers_are_distinct(self):
        for rows in ([], [event(1, "impression")], [event(1, "view", uid="other")],
                     [event(1, "collect", 5), event(2, "uncollect")]):
            result = self.profile(rows)
            self.assertTrue(result.cold_start)
            self.assertFalse(result.history.categories)
            self.assertFalse(result.recent.evidence)
        old = self.profile([event(1, "collect", 60)])
        self.assertFalse(old.cold_start)
        self.assertFalse(old.recent.book_scores)

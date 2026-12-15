import unittest
from math import log1p

from recommendation.itemcf import ItemCF
from recommendation.profile import Interests, Profile


def profile(**scores):
    return Profile(Interests(scores, {}, {}, {}), Interests({}, {}, {}, {}))


class ItemCFTests(unittest.TestCase):
    def test_cosine_support_and_exclusions(self):
        people = {"u": profile(a=5, b=5, c=10), "v": profile(a=2, b=2), "w": profile(c=1)}
        model = ItemCF.fit(people)
        self.assertEqual([code for code, _ in model.neighbors["a"]], ["b"])
        self.assertAlmostEqual(model.neighbors["a"][0][1], 2 / 7)
        self.assertFalse(model.neighbors["c"])
        self.assertEqual(model.scores(profile(a=4), {"c"}), {})
        self.assertAlmostEqual(model.scores(profile(a=4), {"a", "b"})["b"], log1p(4) * 2 / 7)

    def test_ties_and_multiple_seeds(self):
        people = {"v": profile(c=1, b=1, a=1), "u": profile(b=2, a=2, c=2)}
        short = ItemCF.fit(people, max_neighbors=1)
        self.assertEqual(short.neighbors["c"][0][0], "a")
        model = ItemCF.fit(people)
        self.assertEqual(model, ItemCF.fit(dict(reversed(list(people.items())))))
        scores = model.scores(profile(a=2, c=3), {"b"})
        self.assertAlmostEqual(scores["b"], (log1p(2) + log1p(3)) * 2 / 7)

    def test_empty_and_unknown(self):
        self.assertEqual(ItemCF.fit({}).neighbors, {})
        self.assertEqual(ItemCF.fit({"u": profile()}).scores(profile(new=3), {"a"}), {})
        with self.assertRaises(ValueError):
            ItemCF.fit({}, max_neighbors=0)

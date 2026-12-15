import unittest

from prompts.recommendation import Candidate
from recommendation.fusion import Match, Recommendation
from recommendation.selection import select


def choice(rank, **kwargs):
    return {"id": rank, "basis": "recent", "focus": "算法",
            "reason": "可以从算法入手练习拆解编程问题。", **kwargs}


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.hits = [Recommendation(code, .5 / n, (Match("semantic", n, .7, .1),))
                     for n, code in enumerate(("a", "b", "c"), 1)]
        self.pool = [Candidate(n, "趣学算法", "编程", "甲", ("recent", "semantic"), {"semantic": n})
                     for n in range(1, 4)]

    def decide(self, *items):
        return select(self.hits, self.pool, {"items": list(items)}, 2)

    def test_move_candidate_from_below_cut_and_keep_evidence(self):
        result = self.decide(choice(3), choice(1, basis="semantic"))
        self.assertEqual(result.status, "reranked")
        self.assertEqual([p.original_rank for p in result.items], [3, 1])
        self.assertIs(result.items[0].hit, self.hits[2])
        self.assertIn("近期关注过「编程」", result.items[0].reason)
        self.assertIn("算法", result.items[1].reason)

    def test_invalid_ids_or_structure_restore_local_list(self):
        for bad in (0, 4, True, 1.0, "2", None, {}, []):
            result = self.decide(choice(3), choice(bad))
            self.assertEqual(result.status, "invalid_response")
            self.assertEqual([p.hit for p in result.items], self.hits[:2])
        for raw in ([], [choice(2), choice(2)], [choice(3), choice(2), choice(1)], [False]):
            self.assertEqual(self.decide(*raw).status, "invalid_response")
        for raw in (None, {}, {"items": "x"}, {"items": [], "extra": 1}):
            self.assertEqual(select(self.hits, self.pool, raw, 2).status, "invalid_response")

    def test_partial_selection_validates_each_reason_and_backfills(self):
        for invalid in (dict(basis="author"), dict(focus="无人机", reason="可以了解无人机的结构。"),
                        dict(reason="没有提及任何具体主题的建议。"), dict(reason="算法库存还有六本。"),
                        dict(reason="你收藏过这本算法书。"), dict(reason="算法 https://example.com"),
                        dict(reason="<b>算法</b>"), dict(reason="算法" * 50), dict(reason=123),
                        dict(basis=["recent"]), dict(isbn="forged")):
            result = self.decide(choice(2, **invalid), choice(3))
            self.assertEqual(result.status, "partial")
            self.assertEqual([p.hit.isbn for p in result.items], ["c", "a"])
            self.assertIsNone(result.items[1].basis)
            self.assertEqual(result.items[1].reason, self.hits[0].reason)
        self.assertEqual(self.decide(choice(2)).items[1].hit.isbn, "a")

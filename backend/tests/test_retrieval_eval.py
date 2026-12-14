import json
import unittest
from types import SimpleNamespace

from scripts.evaluate_retrieval import DATA, cases_for, evaluate, metrics


class RetrievalEvaluationTest(unittest.TestCase):
    def test_dataset(self):
        cases = json.loads((DATA / "retrieval_queries.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cases), 50)
        self.assertEqual(len(set(c["query"] for c in cases)), len(cases))
        self.assertTrue(all(c["relevant"] for c in cases))

    def test_reject_other_catalog(self):
        with self.assertRaisesRegex(ValueError, "馆藏与评测集不一致"):
            cases_for([])

    def test_cutoff_and_rank(self):
        score = metrics([2, 1, 1, 4, 5, 6], [1, 6])
        self.assertEqual(score["Recall@5"], .5)
        self.assertEqual(score["MRR@5"], .5)
        self.assertAlmostEqual(score["NDCG@5"], .3868528)
        self.assertEqual(metrics([], [1])["MRR@5"], 0)
        self.assertEqual(metrics([2, 1], [1, 2])["NDCG@5"], 1)

    def test_warmup(self):
        calls = []
        def search(q, k):
            calls.append(q)
            return [SimpleNamespace(key=1)]
        result = evaluate(search, [{"query": "q", "relevant": [1]}])
        self.assertEqual(result["queries"], 1)
        self.assertEqual(calls, ["q", "q"])

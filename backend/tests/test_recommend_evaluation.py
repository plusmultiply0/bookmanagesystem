from datetime import date
from unittest import TestCase

from recommendation.dataset import Book, Dataset, TEST, VALIDATION
from recommendation.evaluation import evaluate, metrics, recommend, snapshot, targets
from recommendation.events import clean
from test_recommend_dataset import row


class RecommendationEvaluationTests(TestCase):
    def setUp(self):
        catalog = {k: Book(category, date.min, 1) for k, category in
                   [("a", "推理"), ("b", "文学"), ("c", "科幻"), ("d", "推理")]}
        catalog["late"] = Book("文学", TEST, 1)
        readers = {"u": date.min, "v": date.min, "cold": date.min}
        rows = [
            row(1, "collect", isbn="b"), row(2, "collect", isbn="c"),
            row(3, "uncollect", isbn="b"), row(4, "borrow", isbn="a", user_id="v"),
            row(5, "return_approved", VALIDATION, isbn="a", user_id="v"),
            row(6, "borrow", VALIDATION, isbn="a"),
            row(7, "borrow", VALIDATION, isbn="d"),
            row(8, "borrow", TEST, isbn="late"),
        ]
        events, stats = clean(rows, {c: b.available_on for c, b in catalog.items()}, readers)
        self.data = Dataset("tiny", catalog, readers, events, stats)

    def test_no_future_stock_or_preferences(self):
        history = snapshot(self.data, VALIDATION)
        self.assertEqual(history.candidates("u"), ["b", "c", "d"])
        self.assertEqual(history.preferences("u"), ["科幻"])
        self.assertEqual(history.popularity, {"a": 1})
        labels, excluded = targets(self.data, history, TEST)
        self.assertEqual(labels, {"u": {"d"}})
        self.assertEqual(excluded, {"unavailable": 1})
        later = snapshot(self.data, TEST)
        self.assertEqual(later.candidates("u"), ["b", "c", "late"])
        self.assertEqual(later.popularity["late"], 0)

    def test_metrics(self):
        history = snapshot(self.data, VALIDATION)
        scores = metrics(history, ["b", "d"], {"d", "c"}, 2)
        self.assertEqual(scores["hit_rate"], 1)
        self.assertEqual(scores["precision"], .5)
        self.assertEqual(scores["recall"], .5)
        self.assertAlmostEqual(scores["ndcg"], .3868528)
        self.assertEqual(scores["diversity"], 1)
        self.assertEqual(metrics(history, [], {"d"}, 2)["recall"], 0)
        with self.assertRaises(ValueError):
            metrics(history, ["b", "b"], {"b"}, 2)

    def test_determinism_and_cold_start(self):
        history = snapshot(self.data, VALIDATION)
        self.assertEqual(recommend(history, "cold", "legacy", 10, 1), [])
        self.assertEqual(len(recommend(history, "cold", "category_random", 10, 1)), 3)
        a = evaluate(self.data, 2, 3)
        self.assertEqual(a, evaluate(self.data, 2, 3))
        self.assertEqual(a["test"]["evaluated_users"], 1)
        self.assertEqual(a["test"]["registered"], 3)
        self.assertEqual(a["validation"]["target_pairs"], 1)
        self.assertNotIn("cold", str(a["test"]["baselines"]))

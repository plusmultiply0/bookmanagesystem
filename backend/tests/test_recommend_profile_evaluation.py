import unittest
from datetime import timedelta

from recommendation.dataset import Book, Dataset, START, TEST, VALIDATION
from recommendation.events import clean
from recommendation.profile_evaluation import evaluate_profiles
from test_recommend_dataset import row


class ProfileEvaluationTests(unittest.TestCase):
    def setUp(self):
        books = {"past": Book("历史", START, 1), "new": Book("科幻", START, 1),
                 "target": Book("科幻", START, 1), "other": Book("科幻", START, 1)}
        readers = {"u": START, "cold": START, "future": TEST}
        events = [row(1, "borrow", isbn="past"),
                  row(2, "view", VALIDATION - timedelta(days=1), isbn="new"),
                  row(3, "borrow", VALIDATION, isbn="target"),
                  row(4, "borrow", VALIDATION, isbn="other"),
                  row(5, "borrow", TEST, isbn="new", user_id="cold")]
        rows, stats = clean(events, {code: START for code in books}, readers)
        self.data = Dataset("test", books, readers, rows, stats)

    def test_future_category_targets_and_independent_controls(self):
        report = evaluate_profiles(self.data)
        self.assertEqual(report["validation"]["target_categories"], 1)
        self.assertEqual(report["validation"]["target_books"], 2)
        self.assertEqual(report["validation"]["registered"], 2)
        self.assertEqual(report["profile_counts"], {"history": 1, "recent": 1, "cold_start": 1})
        self.assertEqual(report["borrow_and_collection_frequency"]["recall"], 0)
        self.assertAlmostEqual(report["half_life_days"]["no_decay"]["ndcg"], .63093)
        self.assertEqual(report["half_life_days"]["14"]["ndcg"], 1)
        self.assertEqual(report["selected_days_by_ndcg"], 14)
        self.data.events.pop()  # 整个测试集移除，报告应逐项相同。
        self.assertEqual(report, evaluate_profiles(self.data))

    def test_cold_reader_with_targets_remains_in_denominator(self):
        self.data.events = self.data.events[2:]
        report = evaluate_profiles(self.data)
        self.assertEqual(report["validation"]["evaluated_users"], 1)
        self.assertEqual(report["half_life_days"]["60"]["recall"], 0)
        self.data.events = []
        with self.assertRaises(ValueError):
            evaluate_profiles(self.data)

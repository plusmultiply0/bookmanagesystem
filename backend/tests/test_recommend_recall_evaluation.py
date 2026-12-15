import unittest
from datetime import timedelta

import numpy as np

from recommendation.dataset import Book, Dataset, START, VALIDATION, TEST
from recommendation.events import clean
from recommendation.recall_evaluation import evaluate_recall
from scripts.evaluate_recall import preview
from test_recommend_dataset import row


class RecallEvaluationTests(unittest.TestCase):
    def setUp(self):
        books = {c: Book("历史", START, 4) for c in "abcdef"}
        books["late"] = Book("文学", TEST, 2)
        readers = {"u": START, "v": START, "w": START, "cold": START, "other": TEST}
        rows = [
            row(1, "borrow", isbn="a"), row(2, "borrow", isbn="a", user_id="v"),
            row(3, "view", isbn="b", user_id="v"), row(4, "borrow", isbn="b", user_id="w"),
            row(5, "collect", isbn="a", user_id="w"),
            row(6, "borrow", VALIDATION, isbn="b"),
            row(7, "borrow", VALIDATION + timedelta(days=3), isbn="c", user_id="cold"),
            row(8, "borrow", TEST, isbn="late", user_id="other"),
        ]
        events, stats = clean(rows, {c: b.available_on for c, b in books.items()}, readers)
        self.data = Dataset("tiny", books, readers, events, stats)
        self.vectors = {"a": np.array([1, 0]), "b": np.array([.8, .6])}

    def test_single_channels_and_cold_start(self):
        report = evaluate_recall(self.data, self.vectors)
        result = report["runs"][0]
        self.assertEqual(report["validation"]["registered"], 4)
        self.assertEqual(report["validation"]["evaluated_users"], 2)
        self.assertEqual(report["validation"]["available_with_vector"], 2)
        self.assertEqual(result["itemcf"]["recall"], .5)
        self.assertEqual(result["semantic"]["recall"], .5)
        self.assertEqual(result["candidates"]["union_recall"], 1)
        self.assertEqual(report["selected"]["metrics"]["recall"], 1)
        self.assertEqual(report["selected"]["metrics"]["list_size"], 5.5)
        self.assertEqual(len(report["runs"]), 2)
        self.assertEqual(len(result["fusion"]), 6)
        self.data.events.pop()
        self.assertEqual(evaluate_recall(self.data, self.vectors), report)

    def test_preview_only_uses_registered_readers_and_available_books(self):
        result = preview(self.data, self.vectors, "u")
        self.assertFalse(result["cold_start"])
        self.assertEqual({item["isbn"] for item in result["items"]}, set("bcdef"))
        self.assertIn("itemcf", result["items"][0]["ranks"])
        self.assertTrue(result["items"][0]["reason"])
        cold = preview(self.data, {}, "cold")
        self.assertTrue(cold["cold_start"])
        self.assertEqual(cold["items"][0]["ranks"], {"popular": 1})
        with self.assertRaises(ValueError):
            preview(self.data, self.vectors, "other")

    def test_no_vectors_and_no_targets(self):
        report = evaluate_recall(self.data, {})
        self.assertEqual(report["runs"][0]["semantic"]["list_size"], 0)
        self.assertEqual(report["selected"]["metrics"]["recall"], 1)
        self.data.events = []
        with self.assertRaises(ValueError):
            evaluate_recall(self.data, {})

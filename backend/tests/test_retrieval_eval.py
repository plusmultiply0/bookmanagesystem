import json
import os
import unittest
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

from embeddings.books import Book
from scripts.evaluate_retrieval import DATA, cases_for, evaluate, metrics, queries_version, validate_cases
from scripts.reader_simulation.inputs import seed_catalog


class RetrievalEvaluationTest(unittest.TestCase):
    def test_published_results_match_current_labels(self):
        cases = json.loads((DATA / "retrieval_queries.json").read_text(encoding="utf-8"))
        results = json.loads((DATA / "results.json").read_text(encoding="utf-8"))
        self.assertEqual(results["catalog_sha256"], (DATA / "catalog.sha256").read_text().strip())
        self.assertEqual(results["queries_sha256"], queries_version(cases))
        self.assertEqual(results["queries"], len(cases))
        self.assertEqual(results["relevance_labels"], sum(len(c["relevant"]) for c in cases))
        self.assertEqual(results["unique_relevant_books"], results["catalog_size"])
        self.assertCountEqual(results["measures"], ["bm25", "vector", "hybrid", "rerank"])
        for result in results["measures"].values():
            self.assertEqual(result["queries"], len(cases))
            self.assertEqual(result["Hit@5"], round(1 - len(result["misses"]) / len(cases), 4))

    @patch.dict(os.environ, DATABASE_URL="sqlite://", INDEX_AUTO_SYNC="false", REDIS_ENABLED="false")
    def test_full_dataset_matches_seed_catalog(self):
        # 从空库按正式导入顺序分配编号，不连接开发库或依赖本机索引。
        books = [Book(bid=i, **row) for i, row in enumerate(seed_catalog(include_details=True), 1)]
        self.assertEqual(len(books), 840)
        cases = cases_for(books)
        self.assertEqual(Counter(c["kind"] for c in cases),
                         {"title": 24, "author": 24, "category": 32, "description": 64})
        categories = [c["category"] for c in cases if c["kind"] == "category" and "region" not in c]
        self.assertCountEqual(categories, {b.type for b in books})
        self.assertEqual({i for c in cases for i in c["relevant"]}, {b.bid for b in books})
        answers = {c["query"]: c["relevant"] for c in cases}
        self.assertEqual(len(answers["东野圭吾的书"]), 65)
        self.assertEqual(answers["刘慈欣写过哪些科幻小说"], [4, 16, 160, 169])
        self.assertEqual(answers["小米是怎样创办起来的"], [59, 499])
        self.assertEqual(answers["《长安十二时辰》上下册"], [720, 721])
        self.assertIn(840, answers["推荐几本日本推理小说"])
        self.assertNotIn(673, answers["推荐几本日本推理小说"])
        with self.assertRaisesRegex(ValueError, "馆藏与评测集不一致"):
            cases_for(books[:77])
        with self.assertRaisesRegex(ValueError, "馆藏与评测集不一致"):
            cases_for(books[:-1] + [replace(books[-1], intro="内容已更改")])

    def test_invalid_or_incomplete_labels(self):
        books = [Book(i, author="作者甲", type="文学") for i in (1, 78)]
        case = dict(kind="title", query="书名", relevant=[1])
        for ids in ([], [1, 1], [True], [999], ["1"]):
            with self.subTest(ids=ids), self.assertRaisesRegex(ValueError, "书号"):
                validate_cases([dict(case, relevant=ids)], books)
        with self.assertRaisesRegex(ValueError, "重复"):
            validate_cases([case, dict(case, query=" 书名 ")], books)
        for attrs in [dict(kind="category", category="文学"), dict(kind="author", author="作者甲")]:
            with self.subTest(attrs=attrs), self.assertRaisesRegex(ValueError, "标注"):
                validate_cases([dict(case, **attrs)], books)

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
        self.assertEqual(metrics([1, 1, 2], [2])["MRR@5"], 1 / 3)
        broad = metrics([1, 2, 3, 4, 5], range(1, 11))
        self.assertEqual(broad["Recall@5"], .5)
        self.assertEqual(broad["Recall@5_max"], .5)
        self.assertEqual(broad["NDCG@5"], 1)

    def test_grouped_results_and_misses(self):
        cases = [dict(kind="title", query="a", relevant=[1]),
                 dict(kind="title", query="b", relevant=[78]),
                 dict(kind="author", query="c", relevant=[1, 78])]
        result = evaluate(lambda q, k: [SimpleNamespace(key=1)], cases)
        self.assertEqual(result["misses"], ["b"])
        self.assertEqual(result["Hit@5"], .6667)
        self.assertEqual(result["by_kind"]["title"]["Hit@5"], .5)
        self.assertEqual(result["by_scope"]["original_only"]["Hit@5"], 1)
        self.assertEqual(result["by_scope"]["added_only"]["Hit@5"], 0)
        self.assertEqual(result["by_scope"]["mixed"]["Recall@5"], .5)

    def test_warmup(self):
        calls = []
        def search(q, k):
            calls.append(q)
            return [SimpleNamespace(key=1)]
        result = evaluate(search, [{"query": "q", "relevant": [1]}])
        self.assertEqual(result["queries"], 1)
        self.assertEqual(calls, ["q", "q"])

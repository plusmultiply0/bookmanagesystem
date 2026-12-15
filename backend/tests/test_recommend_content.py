import unittest

import numpy as np

from embeddings.books import Book as IndexBook
from embeddings.index import build_index
from recommendation.profile import Book, Interests
from recommendation.vectors import semantic_scores, snapshot_vectors


class ContentTests(unittest.TestCase):
    def test_offline_hash_join_rejects_ambiguous_or_modified_books(self):
        catalog = {c: Book("文学", author="甲", name=c, publish="乙社") for c in "abcd"}
        details = [dict(isbn=c, name=c, type="文学", author="甲", publish="乙社", intro="内容")
                   for c in "dcba"]
        texts = {100 + i: IndexBook(0, **row).text for i, row in enumerate(details)}
        texts[300] = texts[101]  # c 有两条相同摘要
        index, _ = build_index(texts, "test", lambda batch: [[1, i] for i in range(len(batch))])
        details[0]["intro"] = "修改后的简介"
        catalog["b"] = Book("技术", author="甲", name="b", publish="乙社")
        vectors = snapshot_vectors(catalog, details, index)
        self.assertEqual(list(vectors), ["a"])
        np.testing.assert_array_equal(vectors["a"], index.vectors[3])
        self.assertFalse(snapshot_vectors(catalog, details + [details[-1]], index))

    def test_similarity_respects_pool_and_missing_vectors(self):
        vectors = {"seed": np.array([1, 0]), "same": np.array([1, 0]), "other": np.array([.6, .8]),
                   "opposite": np.array([-1, 0])}
        history = Interests({"seed": 3}, {}, {}, {})
        pool = {"same", "other", "missing", "opposite"}
        self.assertEqual(semantic_scores(history, pool, vectors), {"same": 1, "other": .6})
        self.assertFalse(semantic_scores(history, pool, {}))
        self.assertFalse(semantic_scores(Interests({}, {}, {}, {}), pool, vectors))

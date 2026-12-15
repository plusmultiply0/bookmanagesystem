import unittest

import numpy as np

from embeddings.books import Book
from embeddings.index import build_index
from recommendation.profile import Interests
from recommendation.vectors import catalog_vectors, interest_vector


class InterestVectorTests(unittest.TestCase):
    def test_match_by_id_and_text_not_position(self):
        books = [Book(10, name="甲", isbn="a"), Book(3, name="乙", isbn="b"),
                 Book(4, name="丙", isbn="c"), Book(7, name="丁", isbn="d"),
                 Book(8, name="戊", isbn="d"), Book(9, name="己")]
        texts = {b.bid: b.text for b in books if b.bid != 4}
        texts[3] = "旧版"
        index, _ = build_index(texts, "test", lambda batch: [[i, 1] for i in range(len(batch))])
        vectors = catalog_vectors(books, index)
        self.assertEqual(list(vectors), ["a"])
        np.testing.assert_array_equal(vectors["a"], index.vectors[-1])

    def test_weighted_direction_missing_and_cancelled(self):
        vectors = {"a": np.array([1, 0]), "b": np.array([0, 1]), "c": np.array([-1, 0])}

        def direction(**scores):
            return interest_vector(Interests(scores, {}, {}, {}), vectors)

        result = direction(a=3, b=4, missing=100)
        np.testing.assert_allclose(result, [0.6, 0.8])
        self.assertEqual(result.dtype, np.float32)
        self.assertIsNone(direction())
        self.assertIsNone(direction(missing=10))
        self.assertIsNone(direction(a=1, c=1))

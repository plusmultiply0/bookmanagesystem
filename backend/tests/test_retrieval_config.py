import os
import unittest
from unittest.mock import patch

from retrieval.config import RetrievalConfig


class RetrievalConfigTest(unittest.TestCase):
    def test_env(self):
        with patch.dict(os.environ, {"RERANKER_DEVICE": "cpu", "HYBRID_SEARCH_ENABLED": "true",
                                     "BM25_WEIGHT": "1.5"}, clear=True):
            cfg = RetrievalConfig.from_env()
            self.assertTrue(cfg.hybrid_search_enabled)
            self.assertEqual(cfg.reranker_device, "cpu")
            self.assertEqual(cfg.bm25_weight, 1.5)

    def test_invalid_options(self):
        for key, value in (("reranker_device", "bad"), ("bm25_weight", 0),
                           ("hybrid_cache_ttl", -1), ("reranker_top_k", 16),
                           ("reranker_max_length", 800), ("vector_weight", "nan")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                RetrievalConfig(**{key: value})

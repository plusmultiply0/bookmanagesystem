import unittest
from unittest.mock import Mock, patch

from embeddings.books import Book
from retrieval.config import RetrievalConfig
from retrieval.fusion import Hit
from retrieval.reranker import Reranker
from services.hybrid_search_service import HybridSearchService


class RerankerTest(unittest.TestCase):
    def setUp(self):
        self.cfg = RetrievalConfig(reranker_enabled=True)
        self.books = {i: Book(i, str(i)) for i in (1, 2)}
        self.hits = [Hit(1, .02), Hit(2, .01)]

    @patch("retrieval.reranker.select_device", return_value="cuda")
    def test_oom_retries_once_and_stays_on_cpu(self, select):
        ranker = Reranker(self.cfg)
        ranker._predict = Mock(side_effect=[RuntimeError("OOM"), [-1, 2], [1, 1]])
        self.assertEqual(ranker.rerank("q", self.hits, self.books)[0].bid, 2)
        self.assertEqual(ranker.device, "cpu")
        self.assertEqual(ranker.rerank("q", self.hits, self.books)[0].bid, 1)
        self.assertIsNone(self.hits[0].reranker_score)
        select.assert_called_once()

    def test_explicit_cpu_no_double_retry(self):
        ranker = Reranker(RetrievalConfig(reranker_device="cpu"))
        ranker._predict = Mock(side_effect=RuntimeError())
        with self.assertRaises(RuntimeError):
            ranker.rerank("q", self.hits, self.books)
        ranker._predict.assert_called_once()

    def test_missing_model_keeps_rrf(self):
        service = HybridSearchService(self.cfg)
        service.reranker.rerank = Mock(side_effect=FileNotFoundError())
        self.assertEqual(service._rerank("q", self.hits, self.books), self.hits)
        self.assertIsNone(HybridSearchService(RetrievalConfig()).reranker)

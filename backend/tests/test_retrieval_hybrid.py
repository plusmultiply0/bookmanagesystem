import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from embeddings.books import Book
from embeddings.index import text_hash
from retrieval.bm25_index import BM25Index
from retrieval.config import RetrievalConfig
from retrieval.fusion import fuse
from services.hybrid_search_service import HybridSearchService


class FusionTest(unittest.TestCase):
    def test_weights_duplicates_and_ties(self):
        cfg = RetrievalConfig(hybrid_rrf_k=10, bm25_weight=2)
        hits = fuse([(2, 5), (2, 5), (1, 4)], [(1, .7)], cfg)
        self.assertEqual([h.bid for h in hits], [1, 2])
        self.assertAlmostEqual(hits[0].rrf_score, 2/12 + 1/11)
        self.assertAlmostEqual(hits[1].rrf_score, 2/11)
        self.assertEqual(fuse([(2, 9)], [(1, .1)], RetrievalConfig())[0].bid, 1)


class HybridTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "bm25.json"
        self.books = [Book(1, "白夜行"), Book(2, "三体")]
        BM25Index.build(self.books).save(self.path)
        self.vector = Mock()
        self.vector.rank.return_value = ([(2, .7), (1, .6)], {b.bid: text_hash(b.text) for b in self.books})
        self.service = HybridSearchService(RetrievalConfig(), self.path, lambda: self.vector)
        loader = patch("services.hybrid_search_service.load_books", return_value=self.books)
        loader.start()
        self.addCleanup(loader.stop)

    def test_mixed_and_replaced(self):
        hit = self.service.search("白夜行", 1)[0]
        self.assertEqual(hit.key, 1)
        self.assertEqual(hit.vector_score, .6)
        self.assertGreater(hit.bm25_score, 0)
        self.books[0] = Book(1, "新书")
        self.assertEqual([h.key for h in self.service.search("白夜行")], [2])
        BM25Index.build(self.books).save(self.path)
        self.assertEqual(self.service.search("新书")[0].key, 1)

    def test_degradation(self):
        self.vector.rank.side_effect = RuntimeError()
        self.assertEqual(self.service.search("白夜行")[0].key, 1)
        self.path.write_bytes(b"broken")
        with self.assertRaises(RuntimeError):
            self.service.search("白夜行")
        self.vector.rank.side_effect = None
        self.assertEqual(self.service.search("白夜行")[0].key, 2)

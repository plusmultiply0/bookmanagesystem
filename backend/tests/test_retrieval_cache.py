from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from embeddings.books import Book
from embeddings.index import text_hash
from redis_fixture import LiveRedis
from retrieval.bm25_index import BM25Index
from retrieval.config import RetrievalConfig
from services.hybrid_search_service import HybridSearchService
from services.redis_backend import RedisUnavailable


class HybridCacheTest(LiveRedis):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "index.json"
        self.books = [Book(1, "白夜行", price="90", number=4)]
        BM25Index.build(self.books).save(self.path)
        self.vector = Mock()
        self.vector.version.return_value = "a"
        self.vector.rank.return_value = ([(1, .8)], {1: text_hash(self.books[0].text)})
        loader = patch("services.hybrid_search_service.load_books", return_value=self.books)
        loader.start()
        self.addCleanup(loader.stop)

    def service(self, db, **kwargs):
        return HybridSearchService(RetrievalConfig(**kwargs), self.path, lambda: self.vector, db)

    def test_live_inventory_ttl_and_invalid_rows(self):
        self.service(self.first).search("白夜行")
        key, = self.first.client.scan_iter(match=self.prefix + ":hybrid:*")
        self.assertNotIn("白夜行", key)
        self.assertNotIn("number", self.first.call("get", key))
        self.assertTrue(0 < self.first.call("ttl", key) <= 600)
        self.books[0] = Book(1, "白夜行", price="70", number=0)
        other = self.service(self.second)
        row = other.search("白夜行")[0]
        self.assertEqual((row.price, row.number), ("70", 0))
        self.vector.rank.assert_called_once()
        self.first.call("set", key, "[{}]")
        other.search("白夜行")
        self.assertEqual(self.vector.rank.call_count, 2)
        self.books[0] = Book(1, "编号已复用")
        self.assertFalse(other.search("白夜行"))

    def test_versions_options_and_outage(self):
        service = self.service(self.first)
        service.search("白夜行")
        self.vector.version.return_value = "b"
        service.search("白夜行")
        self.service(self.first, vector_weight=2).search("白夜行")
        service.search("白夜行", 1)
        BM25Index.build([]).save(self.path)
        service.search("白夜行")
        with patch.object(self.first, "call", side_effect=RedisUnavailable()):
            self.assertEqual(service.search("白夜行")[0].key, 1)
        self.assertEqual(self.vector.rank.call_count, 6)

    def test_degraded_result_never_cached(self):
        service = self.service(self.first, reranker_enabled=True)
        service.reranker.rerank = Mock(side_effect=RuntimeError())
        service.search("白夜行")
        service.search("白夜行")
        self.assertEqual(service.reranker.rerank.call_count, 2)
        self.assertFalse(list(self.first.client.scan_iter(match=self.prefix + ":hybrid:*")))

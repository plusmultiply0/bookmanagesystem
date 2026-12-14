from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from embeddings.books import Book
from embeddings.config import EmbeddingConfig
from embeddings.index import build_index
from redis_fixture import LiveRedis
from services.semantic_search_service import SemanticSearchService


class RankingTests(LiveRedis):
    def setUp(self):
        super().setUp()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = EmbeddingConfig(index_path=Path(folder.name) / "books.npz")
        self.books = [Book(1, "星海", number=2), Book(2, "月光", number=3)]
        mock = patch("services.semantic_search_service.load_books", return_value=self.books)
        mock.start()
        self.addCleanup(mock.stop)
        self.a, self.b = [SemanticSearchService(self.config, db) for db in (self.first, self.second)]
        self.a.encoder.encode_query = Mock(return_value=[1, 0])
        self.b.encoder.encode_query = Mock(return_value=[1, 0])
        self.build([[1, 0], [0, 1]])

    def build(self, vectors):
        index, _ = build_index({b.bid: b.text for b in self.books}, self.config.model_key, lambda _: vectors)
        index.save(self.config.index_path)

    def test_cached_ranking_reuses_inference_but_refreshes_stock_and_filters_stale(self):
        self.assertEqual(self.a.search(" 星空 ", 1)[0].number, 2)
        self.books[0] = Book(1, "星海", number=0, price="50")
        books = self.b.search("星空", 2)
        self.assertEqual([b.key for b in books], [1, 2])
        self.assertEqual((books[0].number, books[0].price), (0, "50"))
        self.books[0] = Book(1, "已替换")
        with self.assertLogs("services.semantic_search_service", level="WARNING"):
            self.assertEqual(self.b.search("星空", 1)[0].key, 2)
        self.b.encoder.encode_query.assert_not_called()
        key = self.first.key("ranking", self.a._fingerprint, "星空")
        self.assertGreater(self.first.call("ttl", key), 0)
        self.assertNotIn("星空", key)

    def test_corrupt_payload_recomputed_and_new_index_has_distinct_key(self):
        self.a.search("科幻")
        key = self.first.key("ranking", self.a._fingerprint, "科幻")
        self.first.call("set", key, "[[3,1],[7,0]]", ex=30)
        self.assertEqual(self.b.search("科幻")[0].key, 1)
        self.build([[0, 1], [1, 0]])
        self.assertEqual(self.b.search("科幻")[0].key, 2)
        self.assertEqual(self.b.encoder.encode_query.call_count, 2)

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from embeddings.books import Book
from embeddings.config import EmbeddingConfig
from embeddings.index import BookIndex, build_index
from services.semantic_search_service import SemanticSearchService, get_search_service


class SemanticSearchTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = EmbeddingConfig(index_path=Path(folder.name) / "books.npz")
        self.service = SemanticSearchService(self.config)
        self.books = [Book(1, "白夜行"), Book(2, "三体"), Book(3, "球状闪电")]
        self.write_index([[0, 1], [1, 0], [1, 1]])
        loader = patch("services.semantic_search_service.load_books", return_value=self.books)
        self.load = loader.start()
        self.addCleanup(loader.stop)
        encoder = patch.object(self.service.encoder, "encode_query", return_value=[1, 0])
        self.encode = encoder.start()
        self.addCleanup(encoder.stop)

    def write_index(self, vectors):
        texts = {book.bid: book.text for book in self.books}
        index, _ = build_index(texts, self.config.model_key, lambda _: vectors)
        index.save(self.config.index_path)

    def test_order_and_current_book_details(self):
        self.books[1] = Book(2, "三体", isbn="123", price="22", number=0, pubdate="2008")
        result = self.service.search(" 科幻 ", 2)
        self.encode.assert_called_once_with("科幻")
        self.assertEqual([book.key for book in result], [2, 3])
        self.assertEqual(result[0].score, 1.0)
        self.assertAlmostEqual(result[1].score, 2 ** -0.5)
        self.assertEqual(result[0].number, 0)
        self.assertEqual(result[0].isbn, "123")
        self.assertEqual(result[0].pubdate, "2008")
        self.assertEqual(result[0].price, "22")

    def test_replaced_or_deleted_records_do_not_consume_top_k(self):
        self.load.return_value = [self.books[0], Book(2, "已修改"), Book(4, "新书")]
        with self.assertLogs("services.semantic_search_service", level="WARNING"):
            results = self.service.search("科幻", 1)
        self.assertEqual([book.key for book in results], [1])

    def test_reuses_index_and_sees_atomic_replacement(self):
        with patch.object(BookIndex, "load", wraps=BookIndex.load) as load:
            self.assertEqual(self.service.search("科幻", 1)[0].key, 2)
            self.service.search("另一条查询", 1)
            load.assert_called_once()
            self.write_index([[1, 0], [0, 1], [1, 1]])
            self.assertEqual(self.service.search("科幻", 1)[0].key, 1)
            self.assertEqual(load.call_count, 2)

    def test_index_unavailable_never_serves_stale_cache_and_can_recover(self):
        self.service.search("科幻")
        self.config.index_path.unlink()
        with self.assertRaisesRegex(ValueError, "没有图书索引"):
            self.service.search("科幻")
        self.config.index_path.write_bytes(b"broken")
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "损坏"):
                self.service.search("科幻")
        self.write_index([[1, 0], [0, 1], [1, 1]])
        self.assertEqual(self.service.search("科幻", 1)[0].key, 1)

    def test_concurrent_first_calls_load_one_model_and_index(self):
        start = Barrier(4)
        model = Mock()
        model.encode.return_value = np.array([[1.0, 0.0]])

        def search(_):
            start.wait(timeout=5)
            return get_search_service().search("科幻", 1)[0].key

        with patch("services.semantic_search_service._service", None), patch.object(
            EmbeddingConfig, "from_env", return_value=self.config
        ) as config, patch("embeddings.encoder.select_device", return_value="cpu"), patch(
            "embeddings.encoder._load_model", return_value=model
        ) as load_model, patch.object(BookIndex, "load", wraps=BookIndex.load) as load_index:
            with ThreadPoolExecutor(max_workers=4) as pool:
                self.assertEqual(list(pool.map(search, range(4))), [2] * 4)
            config.assert_called_once()
            load_model.assert_called_once()
            load_index.assert_called_once()
            self.assertEqual(model.encode.call_count, 4)

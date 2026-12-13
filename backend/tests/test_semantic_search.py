from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from embeddings.books import Book
from embeddings.config import EmbeddingConfig
from embeddings.index import build_index
from services.semantic_search_service import SemanticSearchService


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

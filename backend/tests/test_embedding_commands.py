from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from embeddings.books import Book
from embeddings.config import EmbeddingConfig
from scripts.build_embeddings import build
from scripts.search_embeddings import search


class EmbeddingCommandTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "books.npz"
        self.config = EmbeddingConfig(index_path=self.path)
        self.books = [Book(1, "三体"), Book(2, "白夜行"), Book(3, "球状闪电"), Book(4)]
        capture = patch("sys.stdout", new_callable=StringIO)
        self.output = capture.start()
        self.addCleanup(capture.stop)

    @patch("scripts.build_embeddings.load_books")
    @patch("scripts.build_embeddings.EmbeddingEncoder")
    def test_unchanged_build_skips_inference_and_disk_write(self, encoder, books):
        books.return_value = self.books
        encode = encoder.return_value.encode
        encode.return_value = [[1, 0], [0, 1], [1, 1]]
        build(self.config)
        encode.assert_called_once_with([book.text for book in self.books[:3]])
        with patch("scripts.build_embeddings.BookIndex.save") as save:
            build(self.config)
            save.assert_not_called()
        self.assertEqual(encode.call_count, 1)
        self.assertIn("复用 3", self.output.getvalue())
        self.assertIn("跳过空文本 1", self.output.getvalue())

    @patch("scripts.build_embeddings.load_books", return_value=[])
    def test_corrupt_index_requires_explicit_rebuild(self, books):
        self.path.write_bytes(b"invalid")
        with self.assertRaisesRegex(ValueError, "重建"):
            build(self.config)
        books.assert_not_called()
        self.assertEqual(self.path.read_bytes(), b"invalid")
        build(self.config, rebuild=True)
        with patch("services.semantic_search_service.load_books", return_value=[]), patch(
            "services.semantic_search_service.EmbeddingEncoder.encode_query"
        ) as encoder:
            search(self.config, "科幻", 3)
            encoder.assert_not_called()

    def test_search_skips_stale_results_before_applying_top_k(self):
        with patch("scripts.build_embeddings.load_books", return_value=self.books), patch(
            "scripts.build_embeddings.EmbeddingEncoder.encode",
            return_value=[[1, 0], [1, 0], [1, 1]],
        ):
            build(self.config)
        current = [Book(1, "修改后的书"), self.books[2], Book(5, "新增的书")]
        with patch("services.semantic_search_service.load_books", return_value=current), patch(
            "services.semantic_search_service.EmbeddingEncoder.encode_query", return_value=[1, 0]
        ), self.assertLogs(level="WARNING") as logs:
            search(self.config, "科幻", 1)
        self.assertIn("build_embeddings", logs.output[0])
        self.assertIn("《球状闪电》", self.output.getvalue())
        self.assertNotIn("修改后的书", self.output.getvalue())
        self.assertNotIn("白夜行", self.output.getvalue())

    def test_invalid_arguments_or_missing_index_dont_query_database(self):
        with patch("services.semantic_search_service.load_books") as books:
            for query, top_k in [("  ", 1), ("查询", 0), ("查询", 1)]:
                with self.subTest(query=query, top_k=top_k), self.assertRaises(ValueError):
                    search(self.config, query, top_k)
            books.assert_not_called()

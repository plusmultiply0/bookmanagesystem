import tempfile
import unittest
from pathlib import Path

from embeddings.books import Book
from retrieval.bm25_index import BM25Index
from retrieval.tokenizer import tokenize


class BM25Test(unittest.TestCase):
    def test_search(self):
        books = {1: Book(1, "白夜行", "东野圭吾"), 2: Book(2, "夜晚", intro="白夜行")}
        index = BM25Index.build(books.values())
        self.assertEqual(index.rank("推荐《白夜行》", books)[0][0], 1)
        self.assertEqual(index.rank("东野圭吾", books)[0][0], 1)
        self.assertEqual(index.rank("完全不相关", books), [])
        books[1] = Book(1, "别的书")
        self.assertEqual(index.rank("东野圭吾", books), [])
        self.assertEqual(index.rank("白夜行", {}), [])

    def test_normalization_and_empty(self):
        self.assertEqual(tokenize("Ｍａｒｔｉｎ?!"), ["martin"])
        self.assertEqual(BM25Index.build([Book(1)]).rank("空", {}), [])

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "index.json"
            index = BM25Index.build([Book(1, "推理小说")])
            index.save(path)
            self.assertEqual(index.version, BM25Index.load(path).version)
            path.write_bytes(b"{}")
            with self.assertRaises(ValueError):
                BM25Index.load(path)
            with self.assertRaises(ValueError):
                BM25Index(index.rows * 2)

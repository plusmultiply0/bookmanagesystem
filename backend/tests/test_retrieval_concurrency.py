from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase
from unittest.mock import Mock, patch

from embeddings.books import Book
from embeddings.index import text_hash
from retrieval.bm25_index import BM25Index
from retrieval.config import RetrievalConfig
from scripts.evaluate_retrieval import StrictHybrid


class RetrievalConcurrencyTest(TestCase):
    def test_concurrent_first_search_keeps_each_ranking(self):
        books = [Book(1, "白夜行"), Book(2, "三体")]
        vector = Mock()
        hashes = {b.bid: text_hash(b.text) for b in books}
        vector.rank.return_value = ([(2, .8), (1, .7)], hashes)
        cfg = RetrievalConfig(reranker_enabled=True, reranker_device="cpu")
        start = Barrier(4)

        def search(query):
            start.wait(timeout=10)
            return service.search(query)[0].name

        def predict(query, docs):
            return [float(query in doc) for doc in docs]

        with TemporaryDirectory() as tmp, patch("services.hybrid_search_service.load_books", return_value=books):
            path = Path(tmp) / "bm25.json"
            BM25Index.build(books).save(path)
            service = StrictHybrid(cfg, path, lambda: vector)
            queries = ["白夜行", "三体"] * 2
            with patch.object(BM25Index, "load", wraps=BM25Index.load) as loader, \
                    patch.object(service.reranker, "_predict", side_effect=predict), \
                    ThreadPoolExecutor(4) as pool:
                self.assertEqual(list(pool.map(search, queries)), queries)
                loader.assert_called_once()
            vector.rank.side_effect = RuntimeError()
            with self.assertRaisesRegex(RuntimeError, "降级"):
                service.search("三体")

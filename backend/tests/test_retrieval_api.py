import os
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from embeddings.books import Book
from schemas.book import HybridBookResponse


PATH = "/api/books/hybrid-search"


@patch("services.hybrid_search_service.get_hybrid_service")
class HybridApiTest(TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from main import app
        cls.client = TestClient(app)
        cls.addClassCleanup(cls.client.close)

    def test_result(self, service):
        row = HybridBookResponse(**vars(Book(1, "白夜行", number=0)), rrf_score=.02, bm25_score=3)
        service.return_value.search.return_value = [row]
        res = self.client.get(PATH, params={"q": "  推理 "})
        self.assertEqual(res.json(), [row.model_dump()])
        service.return_value.search.assert_called_once_with("推理", 5)

    def test_invalid(self, service):
        for params in ({}, {"q": " "}, {"q": "A"*201}, {"q": "书", "top_k": 0},
                       {"q": "书", "top_k": 51}):
            self.assertEqual(self.client.get(PATH, params=params).status_code, 422)
        service.assert_not_called()

    def test_failures(self, service):
        for err in (SQLAlchemyError, RuntimeError, ImportError):
            service.return_value.search.side_effect = err("internal")
            res = self.client.get(PATH, params={"q": "科幻"})
            self.assertEqual(res.status_code, 503)
            self.assertNotIn("internal", res.text)

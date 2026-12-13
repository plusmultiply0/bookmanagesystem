import os
import sys
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from schemas.book import SemanticBookResponse


PATH = "/api/books/semantic-search"


class SemanticApiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from main import app

        cls.client = TestClient(app)
        cls.addClassCleanup(cls.client.close)

    @patch("services.semantic_search_service.get_search_service")
    def test_default_limit_and_complete_response(self, service):
        book = SemanticBookResponse(
            bid=16, name="三体Ⅱ", author="刘慈欣", type="科幻", intro="小说",
            isbn="123", publish="出版社", price="30", pubdate="2008", number=2, score=0.6,
        )
        service.return_value.search.return_value = [book]
        response = self.client.get(PATH, params={"q": "  外星文明  "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [book.model_dump()])
        self.assertEqual(response.json()[0]["key"], 16)
        service.return_value.search.assert_called_once_with("外星文明", 10)

    @patch("services.semantic_search_service.get_search_service")
    def test_boundaries_and_empty_results(self, service):
        service.return_value.search.return_value = []
        for query, limit in [("书", 1), ("文" * 200, 50)]:
            response = self.client.get(PATH, params={"q": query, "top_k": limit})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), [])
            service.return_value.search.assert_called_with(query, limit)

    @patch("services.semantic_search_service.get_search_service")
    def test_invalid_requests_never_load_model(self, service):
        for params in (
            {}, {"q": ""}, {"q": "  \t"}, {"q": "文" * 201}, {"q": "书", "top_k": "abc"},
            {"q": "书", "top_k": 0}, {"q": "书", "top_k": 51},
        ):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(PATH, params=params).status_code, 422)
        service.assert_not_called()

    @patch("services.semantic_search_service.get_search_service")
    def test_unavailable_resources_return_safe_errors(self, service):
        for error in (ValueError, OSError, RuntimeError, ImportError, SQLAlchemyError):
            service.return_value.search.side_effect = error("internal-details")
            with self.subTest(error=error), patch("api.books.logger.exception"):
                response = self.client.get(PATH, params={"q": "科幻"})
                self.assertEqual(response.status_code, 503)
                self.assertNotIn("internal-details", response.text)

    @patch("services.book_service.search_books", return_value=[])
    def test_missing_ai_dependency_does_not_break_other_routes(self, keyword):
        with patch.dict(sys.modules, {"services.semantic_search_service": None}), patch(
            "api.books.logger.exception"
        ):
            self.assertEqual(self.client.get(PATH, params={"q": "科幻"}).status_code, 503)
            self.assertEqual(self.client.get("/api/health").status_code, 200)
            response = self.client.get("/api/books/search", params={"q": "科幻"})
            self.assertEqual(response.status_code, 200)
            keyword.assert_called_once()

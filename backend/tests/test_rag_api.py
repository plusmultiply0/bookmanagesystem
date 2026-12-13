import os
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from schemas.book import SemanticBookResponse
from schemas.rag import AskResponse
from services.ask_limiter import AskBusy, AskLimiter


PATH = "/api/books/ask"


@patch("services.rag_service.ask")
class AskApiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from main import app
        cls.client = TestClient(app)
        cls.addClassCleanup(cls.client.close)

    def setUp(self):
        limiter = patch("api.books.ask_limiter", AskLimiter())
        limiter.start()
        self.addCleanup(limiter.stop)

    def test_trimmed_question_and_sources(self, ask):
        source = SemanticBookResponse(
            bid=16, name="三体Ⅱ", author="刘慈欣", type="科幻", intro="小说", score=0.5,
            isbn="123", publish="出版社", price="30", pubdate="2008", number=0,
        )
        ask.return_value = AskResponse(answer="本地书单", sources=[source], fallback=True)
        response = self.client.post(PATH, json={"question": " 推荐科幻小说 "})
        self.assertEqual(response.status_code, 200)
        ask.assert_called_once_with("推荐科幻小说", None)
        body = response.json()
        self.assertTrue(body["fallback"])
        self.assertEqual(body["answer"], "本地书单")
        self.assertEqual(body["sources"], [source.model_dump(exclude={"score"})])

    def test_custom_limit_and_empty_sources(self, ask):
        ask.return_value = AskResponse(answer="没有可靠资料", sources=[])
        response = self.client.post(PATH, json={"question": "书" * 500, "top_k": 10})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["sources"], [])
        ask.assert_called_once_with("书" * 500, 10)

    def test_validation_runs_before_inference(self, ask):
        for payload in [
            {}, {"question": "  "}, {"question": "书" * 501}, {"question": "书", "top_k": 0},
            {"question": "书", "top_k": 11}, {"question": "书", "top_k": True},
            {"question": "书", "api_key": "ignored"},
        ]:
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post(PATH, json=payload).status_code, 422)
        ask.assert_not_called()

    def test_unavailable_retrieval_is_sanitized(self, ask):
        for error in (ImportError, OSError, ValueError, SQLAlchemyError):
            ask.side_effect = error("private-details")
            with self.subTest(error=error), patch("api.books.logger.error"):
                response = self.client.post(PATH, json={"question": "科幻"})
                self.assertEqual(response.status_code, 503)
                self.assertNotIn("private-details", response.text)
                self.assertEqual(self.client.get("/api/health").status_code, 200)

    def test_rate_limit_returns_retry_header_before_generation(self, ask):
        ask.return_value = AskResponse(answer="没有可靠资料", sources=[])
        with patch("api.books.ask_limiter", AskLimiter(per_minute=1)):
            self.assertEqual(self.client.post(PATH, json={"question": "推荐"}).status_code, 200)
            busy = self.client.post(PATH, json={"question": "推荐"})
        self.assertEqual(busy.status_code, 429)
        self.assertGreater(int(busy.headers["Retry-After"]), 0)
        ask.assert_called_once()


class AskLimiterTests(TestCase):
    def test_slots_release_after_errors_and_budgets_expire(self):
        limiter = AskLimiter(per_minute=1, concurrency=1)
        with patch("services.ask_limiter.monotonic", return_value=0) as clock:
            with self.assertRaises(ValueError), limiter.slot("first"):
                with self.assertRaises(AskBusy), limiter.slot("another"):
                    self.fail("并发限制失效")
                raise ValueError("模拟推理异常")
            with limiter.slot("another"):
                pass
            with self.assertRaises(AskBusy), limiter.slot("first"):
                self.fail("频率限制失效")
            clock.return_value = 60
            with limiter.slot("first"):
                pass

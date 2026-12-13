"""从 FastAPI 请求到正式书目、向量索引和模型 HTTP 边界的离线联调。"""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from flask import Flask

from embeddings.books import load_books
from embeddings.config import EmbeddingConfig
from embeddings.index import build_index
from services.ask_limiter import AskLimiter
from services.semantic_search_service import SemanticSearchService


class RagIntegrationTests(TestCase):
    def setUp(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            import libraryms
            from libraryms import db
            from libraryms.models import bookitem, booknewitem
            from main import app

        catalog = Flask(__name__)
        catalog.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        db.init_app(catalog)
        with catalog.app_context():
            db.create_all()
            db.session.add_all([
                bookitem(bid=1, name="三体", intro="讲述外星文明与地球的故事", number=0),
                bookitem(bid=2, name="历史读本", intro="介绍历史知识", number=2),
                booknewitem(bid=3, name="未审核书目", number=1),
            ])
            db.session.commit()

        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        for context in (
            patch.dict(os.environ, LLM_API_KEY="test-only", clear=True),
            patch.object(libraryms, "app", catalog),
            patch("services.book_service.flask_app", catalog),
            patch("api.books.ask_limiter", AskLimiter()),
        ):
            context.start()
            self.addCleanup(context.stop)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = EmbeddingConfig(index_path=Path(folder.name) / "books.npz")
        texts = {book.bid: book.text for book in load_books()}
        index, _ = build_index(texts, config.model_key, lambda _: [[1, 0], [0, 1]])
        index.save(config.index_path)
        service = SemanticSearchService(config)
        cached = patch("services.semantic_search_service._service", service)
        cached.start()
        self.addCleanup(cached.stop)
        encoder = patch.object(service.encoder, "encode_query", return_value=[1, 0])
        self.encode = encoder.start()
        self.addCleanup(encoder.stop)
        http = patch("requests.post")
        self.post = http.start()
        self.addCleanup(http.stop)

    def ask(self, question):
        response = self.client.post("/api/books/ask", json={"question": question})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_generation_only_sees_relevant_books_and_cites_verified_sources(self):
        item = {"bid": 1, "reason": "适合喜欢星际探索的读者。", "evidence": "外星文明与地球"}
        payload = {"items": [dict(item, bid=3), item]}
        self.post.return_value.status_code = 200
        self.post.return_value.json.return_value = {
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(payload)}}],
            "usage": {"total_tokens": 56},
        }
        with self.assertLogs("services", level="INFO") as logs:
            result = self.ask("推荐一本关于外星文明的小说")
        self.assertIn("total_tokens=56", " ".join(logs.output))
        self.assertIn("retrieval_ms=", " ".join(logs.output))
        prompt = json.loads(self.post.call_args.kwargs["json"]["messages"][1]["content"])
        self.assertEqual([row["bid"] for row in prompt["catalog"]], [1])
        self.assertNotIn("number", prompt["catalog"][0])
        self.assertFalse(result["fallback"])
        self.assertIn("《三体》", result["answer"])
        self.assertIn(item["evidence"], result["answer"])
        self.assertEqual([s["key"] for s in result["sources"]], [1])
        self.assertEqual(result["sources"][0]["number"], 0)

    def test_no_generation_for_stock_or_unknown_title(self):
        self.assertIn("库存 0 本", self.ask("《三体》还有库存吗？")["answer"])
        self.assertEqual(self.ask("《未审核书目》还有库存吗？")["sources"], [])
        self.encode.assert_not_called()
        self.post.assert_not_called()

    def test_provider_outage_and_no_key_keep_local_search_working(self):
        self.post.return_value.status_code = 429
        with self.assertLogs("services.rag_service", level="WARNING"):
            offline = self.ask("推荐科幻小说")
        self.assertTrue(offline["fallback"])
        self.assertEqual(offline["sources"][0]["key"], 1)
        os.environ.pop("LLM_API_KEY")
        self.assertEqual(self.ask("推荐科幻小说"), offline)
        self.post.assert_called_once()
        for path in ("/api/books/search", "/api/books/semantic-search"):
            response = self.client.get(path, params={"q": "三体"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()[0]["key"], 1)

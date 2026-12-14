"""从 ASGI 到模拟供应商的离线回归，不依赖外网、MySQL 或模型权重。"""

import asyncio
import json
import os
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch

import httpx2 as http
from fastapi.testclient import TestClient
from flask import Flask

from services.ask_limiter import AskLimiter
from services.chat_service import ChatService
from services.rag_config import ChatConfig
from test_chat_api import HISTORY, PATH, parse
from test_rag_service import hit


class ChatFlowTests(TestCase):
    def setUp(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from main import app
            from libraryms import db
            from libraryms.models import bookitem
        self.catalog = Flask(__name__)
        self.catalog.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        db.init_app(self.catalog)
        with self.catalog.app_context():
            db.create_all()
            db.session.add_all([bookitem(bid=i, name=f"馆藏{i}", number=3, intro="太空探索")
                                for i in range(1, 5)])
            db.session.commit()
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        for mock in [
            patch.dict(os.environ, LLM_API_KEY="", RAG_ENABLED="false"),
            patch("services.book_service.flask_app", self.catalog),
            patch("api.books.ask_limiter", AskLimiter()),
            patch("api.chat.get_store", return_value=ChatService(ChatConfig())),
            patch("services.stream_service._retrieve",
                  side_effect=lambda query, limit, score: [hit(i + 1) for i in range(min(limit, 4))]),
        ]:
            mock.start()
            self.addCleanup(mock.stop)
        self.headers = {}
        self.key = None

    def ask(self, question, regenerate=False):
        payload = {"question": question, "top_k": 2}
        if self.key:
            payload["conversation_id"] = self.key
        if regenerate:
            payload["regenerate_id"] = self.request_id
        response = self.client.post(PATH, headers=self.headers, json=payload)
        self.assertIn("event: done", response.text)
        events = parse(response)
        if not self.key:
            self.key = events[0]["conversation_id"]
            self.headers["X-Guest-Token"] = events[0]["guest_token"]
        self.request_id = events[0]["request_id"]
        return next(e["books"] for e in events if "books" in e)

    def test_refresh_and_five_rounds(self):
        from libraryms import db
        from libraryms.models import bookitem

        self.assertEqual([b["key"] for b in self.ask("推荐科幻小说")], [1, 2])
        self.assertEqual(self.ask("第二本介绍一下")[0]["key"], 2)
        with self.catalog.app_context():
            bookitem.query.filter_by(bid=2).update({"number": 0})
            db.session.commit()
        self.assertEqual(self.ask("它还有库存吗")[0]["number"], 0)
        self.assertEqual([b["key"] for b in self.ask("比较前两本")], [1, 2])
        self.assertEqual([b["key"] for b in self.ask("换一批")], [3, 4])
        self.ask("换一批", True)
        self.assertEqual(self.ask("第一本呢")[0]["key"], 3)
        turns = self.client.get(HISTORY + self.key, headers=self.headers).json()["turns"]
        self.assertEqual(len(turns), 5)
        self.assertEqual(turns[0]["question"], "第二本介绍一下")
        self.assertEqual(turns[-2]["question"], "换一批")

    def test_preview_refresh(self):
        self.assertEqual(self.client.get("/preview/books").status_code, 200)

    def test_library_refresh(self):
        for path in ("/home/bookList", "/home/hotRanking", "/home/hotRanking?tab=collect"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)


class StreamingOrderTests(IsolatedAsyncioTestCase):
    async def test_first_delta_does_not_wait_for_provider_completion(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from main import app

        release = asyncio.Event()
        frames = []

        def chunk(content, finish=None):
            frame = {"choices": [{"delta": {"content": content}, "finish_reason": finish}]}
            return ("data: " + json.dumps(frame) + "\n\n").encode()

        class SlowStream(http.AsyncByteStream):
            async def __aiter__(self):
                data = {"bid": 1, "reason": "适合初学者", "evidence": "探索外星文明"}
                yield chunk('{"items":[' + json.dumps(data))
                await release.wait()
                yield chunk("]}", "stop")
                yield b"data: [DONE]\n\n"

        async def send(message):
            if message["type"] == "http.response.body":
                body = message["body"].decode()
                frames.append(body)
                if "event: delta" in body:
                    release.set()

        received = False

        async def receive():
            nonlocal received
            if received:
                await asyncio.Event().wait()
            received = True
            return {"type": "http.request", "body": json.dumps({"question": "推荐科幻小说"}).encode()}

        provider = http.MockTransport(lambda request: http.Response(200, stream=SlowStream()))
        client = http.AsyncClient(transport=provider)
        scope = {"type": "http", "method": "POST", "scheme": "http", "path": PATH,
                 "query_string": b"", "headers": [(b"content-type", b"application/json")],
                 "http_version": "1.1", "asgi": {"version": "3.0"}}
        with (patch.dict(os.environ, LLM_API_KEY="mock", RAG_ENABLED="true"),
              patch("api.books.ask_limiter", AskLimiter()),
              patch("api.chat.get_store", return_value=ChatService(ChatConfig())),
              patch("services.stream_service.resolve", return_value=self.context()),
              patch("services.stream_service._retrieve", return_value=[hit()]),
              patch.object(http, "AsyncClient", return_value=client)):
            await asyncio.wait_for(app(scope, receive, send), timeout=4)
        text = "".join(frames)
        self.assertIn("适合初学者", text)
        self.assertLess(text.index("event: delta"), text.index("event: done"))
        self.assertTrue(client.is_closed)

    @staticmethod
    def context():
        from services.context_service import Context
        return Context("推荐科幻小说")

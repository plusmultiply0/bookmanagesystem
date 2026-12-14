import asyncio
import json
import os
from datetime import timedelta
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from schemas.conversation import Turn
from services.ask_limiter import AskLimiter
from services.chat_service import ChatService
from services.rag_config import ChatConfig
from test_rag_service import hit


PATH = "/api/books/ask/stream"
HISTORY = "/api/books/conversations/"


def parse(response):
    return [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]


async def fake_turn(request, history, request_id, settings):
    yield "delta", {"text": "正文\n第二行"}
    yield "sources", {"books": [hit()]}
    yield "done", Turn(question=request.question, answer="正文\n第二行",
                       request_id=request_id, sources=[hit()])


class ChatApiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from main import app
        cls.client = TestClient(app)
        cls.addClassCleanup(cls.client.close)

    def setUp(self):
        self.store = ChatService(ChatConfig(chat_persistence_enabled=False))
        for mock in [patch("api.books.ask_limiter", AskLimiter()),
                     patch("api.chat.get_store", return_value=self.store),
                     patch("api.chat.stream_turn", fake_turn)]:
            mock.start()
            self.addCleanup(mock.stop)

    def start(self):
        response = self.client.post(PATH, json={"question": "科幻"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/event-stream", response.headers["content-type"])
        self.assertEqual(response.headers["x-accel-buffering"], "no")
        start, delta, sources, done = parse(response)
        self.assertEqual(start["request_id"], done["request_id"])
        self.assertEqual(delta["text"], "正文\n第二行")
        self.assertEqual(sources["books"][0]["key"], 1)
        self.assertIn("event: done", response.text)
        return start

    def test_stream_history_regenerate_and_delete(self):
        start = self.start()
        key = start["conversation_id"]
        path = HISTORY + key
        headers = {"X-Guest-Token": start["guest_token"]}
        payload = {"question": "科幻", "conversation_id": key, "regenerate_id": start["request_id"]}
        self.assertEqual(self.client.post(PATH, headers=headers, json=payload).status_code, 200)
        self.assertEqual(self.client.post(PATH, headers=headers, json=payload).status_code, 409)
        turns = self.client.get(path, headers=headers).json()["turns"]
        self.assertEqual(len(turns), 1)
        self.assertNotEqual(turns[0]["request_id"], start["request_id"])
        self.assertNotIn("topic", turns[0])
        self.assertEqual(self.client.delete(path, headers=headers).status_code, 204)
        self.assertEqual(self.client.get(path, headers=headers).status_code, 404)

    def test_other_guests_cannot_read_delete_or_post(self):
        path = HISTORY + self.start()["conversation_id"]
        for headers, code in [({}, 401), ({"X-Guest-Token": "b" * 43}, 404)]:
            self.assertEqual(self.client.get(path, headers=headers).status_code, code)
            self.assertEqual(self.client.delete(path, headers=headers).status_code, code)
            payload = {"question": "追问", "conversation_id": path.split("/")[-1]}
            self.assertEqual(self.client.post(PATH, headers=headers, json=payload).status_code, code)

    def test_validation_and_quota_before_headers(self):
        self.assertEqual(self.client.post(PATH, json={"question": " "}).status_code, 422)
        with patch("api.books.ask_limiter", AskLimiter(per_minute=1)):
            self.start()
            response = self.client.post(PATH, json={"question": "书"})
            self.assertEqual(response.status_code, 429)
            self.assertIn("retry-after", response.headers)

    def test_login_is_bound_to_signed_role_and_account_id(self):
        from flask_jwt_extended import create_access_token, create_refresh_token
        from libraryms import app

        with app.app_context():
            def issue(role="reader", uid=1, **kw):
                return create_access_token(identity="reader", additional_claims={
                    "account_id": uid, "account_role": role}, **kw)

            token, relogin, other = issue(), issue(), issue(uid=2)
            admin, legacy = issue("admin"), create_access_token(identity="reader")
            refresh = create_refresh_token(identity="reader", additional_claims={
                "account_id": 1, "account_role": "reader"})
            expired = issue(expires_delta=timedelta(seconds=-1))
        headers = {"Authorization": "Bearer " + token}
        response = self.client.post(PATH, headers=headers, json={"question": "科幻"})
        start = parse(response)[0]
        self.assertNotIn("guest_token", start)
        path = HISTORY + start["conversation_id"]
        self.assertEqual(self.client.get(path, headers=headers).status_code, 200)
        self.assertEqual(self.client.get(path, headers={"Authorization": "Bearer " + relogin}).status_code, 200)
        for bad, code in [(other, 404), (admin, 404), (legacy, 401), (refresh, 401),
                          (expired, 401), ("invalid", 401)]:
            headers = {"Authorization": "Bearer " + bad, "X-Guest-Token": "x" * 43}
            self.assertEqual(self.client.get(path, headers=headers).status_code, code)
            self.assertEqual(self.client.delete(path, headers=headers).status_code, code)

    def test_stream_error_sanitized_and_not_saved(self):
        async def broken(*args):
            yield "delta", {"text": "部分回答"}
            raise ValueError("private")
        with patch("api.chat.stream_turn", broken), patch("api.chat.logger.error"):
            response = self.client.post(PATH, json={"question": "推荐书"})
        self.assertNotIn("private", response.text)
        self.assertIn("event: error", response.text)
        self.assertNotIn("event: done", response.text)
        start = parse(response)[0]
        response = self.client.get(HISTORY + start["conversation_id"],
                                   headers={"X-Guest-Token": start["guest_token"]})
        self.assertEqual(response.status_code, 404)


class DisconnectTests(IsolatedAsyncioTestCase):
    async def test_heartbeat_keeps_generation_alive_and_close_cancels_it(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from api.chat import _events
        from schemas.conversation import ChatRequest, History
        closed = asyncio.Event()

        async def delayed(*args):
            try:
                await asyncio.sleep(10)
                yield "delta", {}
            finally:
                closed.set()

        with patch("api.chat.stream_turn", delayed):
            events = _events(ChatRequest(question="测试"), History(conversation_id="1", turns=[]),
                             self.fail, None, ChatConfig(sse_heartbeat_interval=0.01))
            self.assertIn(b"start", await anext(events))
            self.assertIn(b"ping", await anext(events))
            self.assertFalse(closed.is_set())
            await events.aclose()
            self.assertTrue(closed.is_set())

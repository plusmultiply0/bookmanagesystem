import json
import os
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from schemas.conversation import Turn
from services.ask_limiter import AskLimiter
from services.conversation_service import ConversationStore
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
        self.store = ConversationStore(ChatConfig())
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

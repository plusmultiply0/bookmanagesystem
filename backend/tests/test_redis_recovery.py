import os
from unittest import TestCase
from unittest.mock import patch

import redis
from fastapi.testclient import TestClient

from redis_fixture import LiveRedis
from schemas.conversation import ChatRequest, Turn
from services.chat_service import ChatService
from services.conversation_service import ConversationError
from services.rag_config import ChatConfig
from services.redis_backend import RedisBackend, RedisConfig, get_redis
from test_chat_repository import ChatDatabase


class HealthTests(TestCase):
    def setUp(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from main import app
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def health(self, db):
        with patch("main.get_redis", return_value=db):
            return self.client.get("/api/health/redis")

    def test_local_and_invalid_settings(self):
        response = self.health(RedisBackend(RedisConfig()))
        self.assertEqual(response.json()["status"], "disabled")
        with patch.dict(os.environ, REDIS_PORT="oops", clear=True):
            get_redis.cache_clear()
            self.addCleanup(get_redis.cache_clear)
            with self.assertLogs("services.redis_backend"):
                response = self.health(get_redis())
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["status"], "invalid_config")

    def test_timeout_and_recovery_without_leaking_details(self):
        db = RedisBackend(RedisConfig(redis_enabled=True))
        self.addCleanup(db.close)
        with (patch("services.redis_backend.monotonic", return_value=10) as clock,
              patch.object(db.client, "ping", side_effect=[redis.TimeoutError("sensitive"), True]) as ping,
              self.assertLogs("services.redis_backend") as logs):
            response = self.health(db)
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["status"], "degraded")
            self.assertNotIn("sensitive", response.text + str(logs.output))
            self.assertEqual(self.client.get("/api/health").status_code, 200)
            self.assertEqual(self.health(db).status_code, 503)
            self.assertEqual(ping.call_count, 1)
            clock.return_value = 16
            self.assertEqual(self.health(db).json()["status"], "ok")


class FailoverTests(LiveRedis, ChatDatabase):
    def test_existing_guest_unavailable_new_guest_local_and_mysql_keeps_working(self):
        service = ChatService(self.config, self.repo, self.first)
        req = ChatRequest(question="问答")
        with service.reserve("guest", req) as (history, save):
            save(self.turn())
        shared = history.conversation_id
        with (patch.object(self.first.client, "eval", side_effect=redis.ConnectionError("down")),
              patch("services.redis_backend.monotonic", return_value=10) as clock,
              self.assertLogs("services.redis_backend")):
            with service.reserve("guest", req) as (history, save):
                save(Turn(question="新问题", answer="本地回答", sources=[]))
            local = history.conversation_id
            self.assertFalse(local.startswith("r."))
            with self.assertRaises(ConversationError) as error:
                service.history("guest", shared)
            self.assertEqual(error.exception.status, 503)
            with service.reserve(self.owner, req) as (_, save):
                account = save(self.turn())
            self.assertEqual(len(service.history(self.owner, account.conversation_id).turns), 1)
            clock.return_value = 16
            self.assertEqual(self.first.health()["status"], "ok")
            self.assertEqual(service.history("guest", local).turns[0].answer, "本地回答")
        self.assertEqual(service.history("guest", shared).turns[0].question, self.turn().question)

    def test_loss_of_lock_during_save_does_not_create_partial_turn(self):
        service = ChatService(ChatConfig(), self.repo, self.first)
        with service.reserve(self.owner, ChatRequest(question="查书")) as (_, save):
            with (patch.object(self.first.client, "eval", side_effect=redis.TimeoutError()),
                  self.assertLogs("services.redis_backend"), self.assertRaises(ConversationError)):
                save(self.turn())
        self.assertFalse(self.repo.list_page(self.owner, 1, 1).items)

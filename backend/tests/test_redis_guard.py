from unittest.mock import patch

from redis_fixture import LiveRedis
from schemas.conversation import ChatRequest
from services.chat_service import ChatService
from services.conversation_service import ConversationError
from test_chat_repository import ChatDatabase


class GuardTests(LiveRedis, ChatDatabase):
    def setUp(self):
        super().setUp()
        self.a, self.b = [ChatService(self.config, self.repo, db) for db in (self.first, self.second)]
        self.repo.save(self.owner, "key", None, self.turn())
        self.request = ChatRequest(question="追问", conversation_id="key")

    def test_exclusive_same_key_and_clear(self):
        with self.a.reserve(self.owner, self.request):
            with self.assertRaises(ConversationError) as err, self.b.reserve(self.owner, self.request):
                self.fail()
            self.assertEqual(err.exception.status, 409)
            with self.assertRaises(ConversationError):
                self.b.clear(self.owner)
            with self.b.reserve(self.owner, ChatRequest(question="另一本")):
                pass
        with self.b.reserve(self.owner, self.request) as (_, save):
            save(self.turn())
        self.assertEqual(self.a.clear(self.owner), 1)

    def test_replaced_owner_cannot_write_or_release_new_lock(self):
        key = self.first.key("chat-lock", self.owner, "key")
        with self.a.reserve(self.owner, self.request) as (_, save):
            self.second.call("set", key, "new-token", ex=4)
            with self.assertRaises(ConversationError):
                save(self.turn())
        self.assertEqual(self.second.call("get", key), "new-token")
        self.assertEqual(self.repo.history_version(self.owner, "key"), 1)

    def test_guest_exclusion_and_release_on_error(self):
        with self.a.reserve("guest", ChatRequest(question="1")) as (page, save):
            save(self.turn())
        req = ChatRequest(question="2", conversation_id=page.conversation_id)
        with self.assertRaises(ValueError), self.b.reserve("guest", req):
            with self.assertRaises(ConversationError), self.a.reserve("guest", req):
                self.fail()
            raise ValueError("cancelled")
        with self.a.reserve("guest", req) as (history, _):
            self.assertEqual(len(history.turns), 1)

    def test_db_versions_still_protect_without_redis(self):
        from services.redis_backend import RedisUnavailable
        with patch.object(self.first, "call", side_effect=RedisUnavailable):
            with self.a.reserve(self.owner, self.request) as (_, first_save):
                with self.b.reserve(self.owner, self.request) as (_, second_save):
                    second_save(self.turn())
                with self.assertRaises(ConversationError):
                    first_save(self.turn())

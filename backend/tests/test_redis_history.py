from datetime import timedelta
from unittest.mock import patch

from redis_fixture import LiveRedis
from services.chat_service import ChatService
from services.conversation_service import ConversationError
from test_chat_repository import ChatDatabase


class CacheTests(LiveRedis, ChatDatabase):
    def setUp(self):
        super().setUp()
        self.a, self.b = [ChatService(self.config, self.repo, db) for db in (self.first, self.second)]
        self.repo.save(self.owner, "chat", None, self.turn())

    def test_hit_version_and_isolation(self):
        self.a.history(self.owner, "chat")
        with patch.object(self.repo, "history", wraps=self.repo.history) as load:
            page = self.b.history(self.owner, "chat")
            load.assert_not_called()
            self.assertEqual(page.turns[0].sources[0].key, 3)
            self.repo.rename(self.owner, "chat", "改名")
            self.assertEqual(self.a.history(self.owner, "chat").title, "改名")
            self.assertEqual(load.call_count, 1)
        with self.assertRaises(ConversationError):
            self.b.history(self.admin, "chat")
        self.now += timedelta(days=91)
        with self.assertRaises(ConversationError):
            self.b.history(self.owner, "chat")

    def test_corruption_and_clear(self):
        self.a.history(self.owner, "chat")
        name = self.a.cache._account(self.owner)
        field = self.a.cache._field("chat", 20)
        self.assertGreater(self.first.call("httl", name, field)[0], 0)
        self.first.call("hset", name, field, "bad")
        self.assertEqual(self.b.history(self.owner, "chat").version, 1)
        self.b.clear(self.owner)
        self.assertFalse(self.first.call("exists", name))

    def test_rename_and_delete_evict_cached_pages(self):
        name = self.a.cache._account(self.owner)
        self.a.history(self.owner, "chat")
        self.b.rename(self.owner, "chat", "新名")
        self.assertFalse(self.first.call("exists", name))
        self.a.history(self.owner, "chat")
        self.b.delete(self.owner, "chat")
        self.assertFalse(self.first.call("exists", name))

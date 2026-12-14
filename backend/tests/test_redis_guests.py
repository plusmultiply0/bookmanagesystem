from redis_fixture import LiveRedis
from schemas.conversation import ChatRequest, Turn
from services.chat_service import ChatService
from services.conversation_service import ConversationError
from services.rag_config import ChatConfig
from test_rag_service import hit


class GuestTests(LiveRedis):
    def setUp(self):
        super().setUp()
        config = ChatConfig(chat_max_rounds=2, chat_max_sessions=2)
        self.a, self.b = [ChatService(config, object(), db) for db in (self.first, self.second)]

    def send(self, service, question, key=None, regenerate=None):
        req = ChatRequest(question=question, conversation_id=key, regenerate_id=regenerate)
        with service.reserve("guest:a", req) as (history, save):
            save(Turn(question=question, answer="回答", sources=[hit()], reference_ids=[1]))
            return history.conversation_id

    def test_shared_history_ttl_trimming_and_regeneration(self):
        key = self.send(self.a, "1")
        self.send(self.b, "2", key)
        self.send(self.a, "3", key)
        page = self.b.history("guest:a", key)
        self.assertEqual([t.question for t in page.turns], ["2", "3"])
        self.assertEqual(page.turns[0].sources[0].key, 1)
        self.send(self.b, "3", key, page.turns[-1].request_id)
        self.assertEqual(len(self.a.history("guest:a", key).turns), 2)
        real = self.first.key("guest", "guest:a", key)
        self.assertGreater(self.first.call("ttl", real), 0)
        self.first.call("expire", real, 0)
        with self.assertRaises(ConversationError):
            self.b.history("guest:a", key)

    def test_isolation_delete_and_cancel(self):
        key = self.send(self.a, "1")
        with self.assertRaises(ConversationError):
            self.b.delete("guest:b", key)
        req = ChatRequest(question="追问", conversation_id=key)
        with self.a.reserve("guest:a", req) as (_, save):
            self.b.delete("guest:a", key)
            with self.assertRaises(ConversationError):
                save(Turn(question="追问", answer="晚到", sources=[]))
        with self.a.reserve("guest:a", ChatRequest(question="取消")) as (history, _):
            pass
        with self.assertRaises(ConversationError):
            self.b.history("guest:a", history.conversation_id)

    def test_lru(self):
        first, second = self.send(self.a, "1"), self.send(self.b, "2")
        self.a.history("guest:a", first)
        self.send(self.a, "3")
        with self.assertRaises(ConversationError):
            self.b.history("guest:a", second)

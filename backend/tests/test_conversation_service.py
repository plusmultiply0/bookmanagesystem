from unittest import TestCase

from schemas.conversation import ChatRequest, Turn
from services.conversation_service import ConversationError, ConversationStore
from services.rag_config import ChatConfig


class ConversationTests(TestCase):
    def setUp(self):
        self.now = 0
        config = ChatConfig(chat_session_ttl=10, chat_max_sessions=2, chat_max_rounds=2)
        self.store = ConversationStore(config, clock=lambda: self.now)

    def send(self, q="查书", key=None):
        with self.store.reserve("a", ChatRequest(question=q, conversation_id=key)) as (history, save):
            save(Turn(question=q, answer="回答", sources=[]))
            return history.conversation_id

    def test_isolation_expiry_and_deletion(self):
        key = self.send()
        for operation in (self.store.history, self.store.delete):
            with self.assertRaises(ConversationError) as err:
                operation("b", key)
            self.assertEqual(err.exception.status, 404)
        self.now = 9
        self.assertEqual(len(self.store.history("a", key).turns), 1)
        self.now = 19
        with self.assertRaises(ConversationError):
            self.store.history("a", key)
        other = self.send()
        self.store.delete("a", other)
        with self.assertRaises(ConversationError):
            self.store.history("a", other)

    def test_round_limit_and_atomic_regenerate(self):
        key = self.send("1")
        self.send("2", key)
        self.send("3", key)
        turns = self.store.history("a", key).turns
        self.assertEqual([t.question for t in turns], ["2", "3"])
        req = ChatRequest(question="3", conversation_id=key, regenerate_id=turns[-1].request_id)
        with self.store.reserve("a", req) as (view, _):
            self.assertEqual(len(view.turns), 1)
        self.assertEqual(self.store.history("a", key).turns, turns)
        with self.store.reserve("a", req) as (_, save):
            save(Turn(question="3", answer="新回答", sources=[]))
        self.assertEqual(self.store.history("a", key).turns[-1].answer, "新回答")
        with self.assertRaises(ConversationError), self.store.reserve("a", req):
            self.fail()

    def test_busy_conversation_and_capacity(self):
        key = self.send()
        req = ChatRequest(question="2", conversation_id=key)
        with self.store.reserve("a", req):
            with self.assertRaises(ConversationError) as err:
                self.send("重复", key)
            self.assertEqual(err.exception.status, 409)
            old = self.send()
            self.send()
            with self.assertRaises(ConversationError):
                self.store.history("a", old)
        self.send("3", key)

    def test_cancellation_does_not_persist_or_resurrect(self):
        with self.store.reserve("a", ChatRequest(question="a")) as (view, _):
            key = view.conversation_id
        with self.assertRaises(ConversationError):
            self.store.history("a", key)
        with self.store.reserve("a", ChatRequest(question="a")) as (view, save):
            self.store.delete("a", view.conversation_id)
            with self.assertRaises(ConversationError):
                save(Turn(question="a", answer="late", sources=[]))

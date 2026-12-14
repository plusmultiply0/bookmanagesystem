from schemas.conversation import ChatRequest
from services.chat_service import ChatService
from services.conversation_service import ConversationError
from test_chat_repository import ChatDatabase


class DualStorageTests(ChatDatabase):
    def setUp(self):
        super().setUp()
        self.service = ChatService(self.config, self.repo)

    def send(self, owner, question, key=None):
        request = ChatRequest(question=question, conversation_id=key)
        with self.service.reserve(owner, request) as (history, save):
            save(self.turn(question))
            return history.conversation_id

    def test_restart_keeps_accounts_only(self):
        key = self.send(self.owner, "持久")
        guest = self.send("guest:token", "临时")
        other = ChatService(self.config, self.repo)
        self.assertEqual(other.history(self.owner, key).turns[0].question, "持久")
        with self.assertRaises(ConversationError):
            other.history("guest:token", guest)
        with self.assertRaises(ConversationError):
            other.managed("guest:token")
        self.assertEqual(len(self.repo.list_page(self.owner, 1, 5).items), 1)

    def test_disable_persistence(self):
        self.service = ChatService(self.config.model_copy(update={"chat_persistence_enabled": False}), self.repo)
        key = self.send(self.owner, "单次")
        self.assertEqual(len(self.service.history(self.owner, key).turns), 1)
        self.assertFalse(self.repo.list_page(self.owner, 1, 5).items)
        with self.assertRaises(ConversationError):
            self.service.managed(self.owner)

    def test_cancel_busy_and_deleted_conversation(self):
        req = ChatRequest(question="取消")
        with self.service.reserve(self.owner, req):
            pass
        self.assertFalse(self.repo.list_page(self.owner, 1, 5).items)
        req.conversation_id = self.send(self.owner, "首次")
        with self.service.reserve(self.owner, req) as (_, save):
            with self.assertRaises(ConversationError):
                self.send(self.owner, "重复", req.conversation_id)
            with self.assertRaises(ConversationError):
                self.service.clear(self.owner)
            self.service.delete(self.owner, req.conversation_id)
            with self.assertRaises(ConversationError):
                save(self.turn())
        self.assertFalse(self.repo.list_page(self.owner, 1, 5).items)

    def test_context_window_does_not_trim_saved_history(self):
        key = self.send(self.owner, "1")
        self.send(self.owner, "2", key)
        self.send(self.owner, "3", key)
        req = ChatRequest(question="4", conversation_id=key)
        with self.service.reserve(self.owner, req) as (history, _):
            self.assertEqual([t.question for t in history.turns], ["2", "3"])
        req.question, req.regenerate_id = "3", history.turns[-1].request_id
        with self.service.reserve(self.owner, req) as (prior, _):
            self.assertEqual([t.question for t in prior.turns], ["1", "2"])
        self.assertEqual(len(self.service.history(self.owner, key).turns), 3)

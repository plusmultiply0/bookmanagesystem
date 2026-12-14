import os
from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import patch

from flask import Flask

from schemas.conversation import Turn
from services.conversation_service import Account, ConversationError
from services.rag_config import ChatConfig
from test_rag_service import hit


class ChatDatabase(TestCase):
    def setUp(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import db
            from libraryms.models import normalusr, adminusr
            from services.chat_repository import ChatRepository

        self.app = Flask(__name__)
        self.app.config.update(SQLALCHEMY_DATABASE_URI="sqlite://", JWT_SECRET_KEY="test-only")
        db.init_app(self.app)
        with self.app.app_context():
            db.create_all()
            db.session.add_all([normalusr(nid=1, username="user"), normalusr(nid=2, username="other"),
                                adminusr(aid=1, username="user")])
            db.session.commit()
        self.now = datetime(2026, 1, 1)
        self.owner = Account("reader", 1)
        self.admin = Account("admin", 1)
        self.config = ChatConfig(chat_max_conversations_per_user=3, chat_max_rounds=2)
        self.repo = ChatRepository(self.config, self.app, lambda: self.now)

    def turn(self, text="借一本书"):
        return Turn(question=text, answer="回答", topic="科幻", reference_ids=[1, 3],
                    focus_id=3, sources=[hit(3)], fallback=True)


class RepositoryTests(ChatDatabase):
    def test_list_rename_capacity_and_isolation(self):
        first = self.repo.create(self.owner)
        self.now += timedelta(seconds=1)
        second = self.repo.create(self.owner, "第二个")
        self.assertEqual(self.repo.list_page(self.owner, 1, 1).items, [second])
        self.assertEqual(self.repo.list_page(self.owner, 2, 1).items, [first])
        key = first.conversation_id
        self.assertEqual(self.repo.rename(self.owner, key, " 更名 ").title, "更名")
        for op in [lambda: self.repo.rename(self.admin, key, "其他"),
                   lambda: self.repo.delete(self.admin, key), lambda: self.repo.history(self.admin, key, 2)]:
            with self.assertRaises(ConversationError) as exc:
                op()
            self.assertEqual(exc.exception.status, 404)
        self.repo.create(self.owner)
        with self.assertRaises(ConversationError):
            self.repo.create(self.owner)
        self.repo.create(self.admin)
        self.assertEqual(self.repo.clear(self.owner), 3)
        self.assertEqual(len(self.repo.list_page(self.admin, 1, 5).items), 1)

    def test_message_pages_and_snapshot_roundtrip(self):
        for i in range(5):
            self.repo.save(self.owner, "key", i or None, self.turn(str(i)))
        recent = self.repo.history(self.owner, "key", 2)
        self.assertEqual([t.question for t in recent.turns], ["3", "4"])
        self.assertEqual(recent.title, "0")
        self.assertEqual(recent.turns[0].sources[0].key, 3)
        self.assertEqual(recent.turns[0].focus_id, 3)
        earlier = self.repo.history(self.owner, "key", 3, recent.next_before)
        self.assertEqual([t.question for t in earlier.turns], ["0", "1", "2"])
        self.assertIsNone(earlier.next_before)

    def test_version_check_and_transaction_rollback(self):
        turn = self.turn()
        self.repo.save(self.owner, "key", None, turn)
        with self.assertRaises(ConversationError) as stale:
            self.repo.save(self.owner, "key", 0, self.turn())
        self.assertEqual(stale.exception.status, 409)
        with self.assertRaises(ConversationError):
            self.repo.save(self.owner, "key", 1, turn)  # Duplicate request_id.
        self.assertEqual(self.repo.history(self.owner, "key", 1).version, 1)
        self.repo.save(self.owner, "key", 1, self.turn(), turn.request_id)
        history = self.repo.history(self.owner, "key", 3)
        self.assertEqual(len(history.turns), 1)
        self.assertNotEqual(history.turns[0].request_id, turn.request_id)

    def test_expiration_removes_messages_and_conversations(self):
        from libraryms.chat_models import ChatMessage
        self.repo.save(self.owner, "key", None, self.turn())
        self.now += timedelta(days=91)
        self.assertFalse(self.repo.list_page(self.owner, 1, 5).items)
        self.assertEqual(self.repo.prune(), 1)
        with self.app.app_context():
            self.assertEqual(ChatMessage.query.count(), 0)

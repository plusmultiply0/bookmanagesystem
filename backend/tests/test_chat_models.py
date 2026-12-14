import os
from unittest import TestCase
from unittest.mock import patch

from flask import Flask
from sqlalchemy import inspect

from services.rag_config import ChatConfig


class ChatModelTests(TestCase):
    def test_chat_init_is_idempotent_and_scoped(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import app, db
        test = Flask(__name__)
        test.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        db.init_app(test)
        test.cli.add_command(app.cli.commands["init-chat-db"])
        with test.app_context():
            runner = test.test_cli_runner()
            for _ in range(2):
                result = runner.invoke(args=["init-chat-db"])
                self.assertEqual(result.exit_code, 0, result.exception)
            schema = inspect(db.engine)
            self.assertEqual(set(schema.get_table_names()), {"chat_conversation", "chat_message"})
            self.assertEqual(schema.get_foreign_keys("chat_message")[0]["referred_table"], "chat_conversation")
            self.assertEqual(schema.get_unique_constraints("chat_message")[0]["column_names"], ["request_id"])

    def test_server_limits(self):
        self.assertTrue(ChatConfig().chat_persistence_enabled)
        for field in ("chat_history_page_size", "chat_max_conversations_per_user",
                      "chat_title_max_length", "chat_history_retention_days"):
            with self.assertRaises(ValueError):
                ChatConfig(**{field: 0})

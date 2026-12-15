"""真实 SQLAlchemy 文件库重连与跨服务并发回归。"""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from flask import Flask

from schemas.conversation import ChatRequest
from services.ask_limiter import AskLimiter
from services.chat_service import ChatService
from services.conversation_service import ConversationError
from services.rag_config import ChatConfig
from test_chat_api import PATH, parse
from test_chat_repository import ChatDatabase
from login_fixture import verified_login


class RestartTest(TestCase):
    def test_reopen_database_relogin_and_continue_real_followup(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from main import app, flask_app
            from libraryms import db
            from libraryms.models import normalusr, bookitem
            from libraryms.views import login
            from services.chat_repository import ChatRepository
        from flask_jwt_extended import JWTManager
        config = ChatConfig()
        with TemporaryDirectory() as folder, TestClient(app) as client:
            for first in (True, False):
                # 重新创建 Flask 实例、引擎、登录令牌、服务和会话仓库。
                catalog = Flask(__name__)
                catalog.config.update(SQLALCHEMY_DATABASE_URI="sqlite:///" + (Path(folder) / "chat.db").as_posix(),
                                      JWT_SECRET_KEY=flask_app.config["JWT_SECRET_KEY"])
                db.init_app(catalog)
                JWTManager(catalog)
                catalog.add_url_rule("/login", view_func=login, methods=["POST"])
                with catalog.app_context():
                    if first:
                        db.create_all()
                        db.session.add_all([normalusr(nid=1, username="reader", password="fixture"),
                                            bookitem(bid=1, name="星海", author="作者", number=3)])
                    else:
                        bookitem.query.filter_by(bid=1).update({"number": 0})
                    db.session.commit()
                    engine = db.engine
                try:
                    result = verified_login(catalog.test_client(), username="reader", password="fixture")
                    token = result.get_json()["access_token"]
                    headers = {"Authorization": "Bearer " + token}
                    store = ChatService(config, ChatRepository(config, catalog))
                    with (patch("api.chat.flask_app", catalog),
                          patch("api.chat.get_store", return_value=store),
                          patch("api.books.ask_limiter", AskLimiter()),
                          patch("services.book_service.flask_app", catalog),
                          patch.dict(os.environ, LLM_API_KEY="", RAG_ENABLED="false")):
                        if first:
                            response = client.post(PATH, headers=headers, json={"question": "《星海》的作者是谁"})
                            key = parse(response)[-1]["conversation"]["conversation_id"]
                        else:
                            url = "/api/books/conversations"
                            items = client.get(url, headers=headers).json()["items"]
                            self.assertEqual([item["conversation_id"] for item in items], [key])
                            result = client.post(PATH, headers=headers, json={
                                "conversation_id": key, "question": "它还有库存吗",
                            })
                            self.assertIn("event: done", result.text)
                            history = client.get(url + "/" + key, headers=headers).json()["turns"]
                            self.assertEqual([t["sources"][0]["number"] for t in history], [3, 0])
                            self.assertIn("库存 0 本", history[-1]["answer"])
                finally:
                    engine.dispose()


class VersionTests(ChatDatabase):
    def test_late_response_cannot_overwrite_replacement_from_other_service(self):
        one = ChatService(self.config, self.repo)
        two = ChatService(self.config, self.repo)
        turn = self.turn()
        self.repo.save(self.owner, "key", None, turn)
        req = ChatRequest(question=turn.question, conversation_id="key", regenerate_id=turn.request_id)
        with one.reserve(self.owner, req) as (_, save_late), two.reserve(self.owner, req) as (_, save):
            winner = self.turn()
            save(winner)
            with self.assertRaises(ConversationError) as stale:
                save_late(self.turn())
        self.assertEqual(stale.exception.status, 409)
        history = self.repo.history(self.owner, "key", 5)
        self.assertEqual([item.request_id for item in history.turns], [winner.request_id])

from unittest.mock import patch

from services.ask_limiter import AskLimiter
from services.chat_service import ChatService
from services.conversation_service import ConversationError
from test_chat_api import PATH, fake_turn, parse
from test_history_api import HistoryAPI, URL


class PersistedStreaming(HistoryAPI):
    def setUp(self):
        super().setUp()
        for mock in [patch("api.books.ask_limiter", AskLimiter()), patch("api.chat.stream_turn", fake_turn)]:
            mock.start()
            self.addCleanup(mock.stop)

    def ask(self, question, **kwargs):
        return self.client.post(PATH, headers=self.auth(), json={"question": question, **kwargs})

    def test_done_after_commit_and_resume_after_restart(self):
        response = self.ask("推荐  几本书")
        done = parse(response)[-1]
        saved = done["conversation"]
        self.assertEqual(saved["title"], "推荐 几本书")
        key = saved["conversation_id"]
        path = URL + "/" + key
        with patch("api.chat.get_store", return_value=ChatService(self.config, self.repo)):
            self.assertEqual(self.client.get(path, headers=self.auth()).json()["turns"][0]["request_id"],
                             done["request_id"])
            follow = self.ask("第二本", conversation_id=key, conversation_version=1)
            newer = parse(follow)[-1]
            self.assertEqual(newer["conversation"]["version"], 2)
            self.assertEqual(self.ask("过时", conversation_id=key, conversation_version=1).status_code, 409)
            again = self.ask("第二本", conversation_id=key, regenerate_id=newer["request_id"])
            self.assertIn("event: done", again.text)
            history = self.client.get(path, headers=self.auth()).json()
            self.assertEqual(len(history["turns"]), 2)
            self.assertEqual(history["turns"][-1]["request_id"], parse(again)[-1]["request_id"])

    def test_no_partial_messages_or_new_session_on_failure(self):
        async def interrupted(*args):
            yield "delta", {"text": "部分"}
            yield "error", {"message": "失败"}
        with patch("api.chat.stream_turn", interrupted):
            self.assertNotIn("event: done", self.ask("首次").text)
        self.assertFalse(self.repo.list_page(self.owner, 1, 3).items)
        original = parse(self.ask("完整"))[-1]
        key = original["conversation"]["conversation_id"]
        with patch.object(self.repo, "save", side_effect=ConversationError(503, "保存失败")):
            response = self.ask("完整", conversation_id=key, regenerate_id=original["request_id"])
            self.assertIn("event: error", response.text)
            self.assertNotIn("event: done", response.text)
        self.assertEqual(self.repo.history(self.owner, key, 1).turns[0].request_id, original["request_id"])

    def test_capacity_before_generation(self):
        for _ in range(3):
            self.repo.create(self.owner)
        with patch("api.chat.stream_turn") as generate:
            self.assertEqual(self.ask("新问题").status_code, 409)
            generate.assert_not_called()

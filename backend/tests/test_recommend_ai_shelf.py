import os
from unittest.mock import patch

from services.ask_limiter import AskBusy
from test_recommend_selection import choice
from test_recommend_shelf import ShelfFixture, URL


class AIShelfTests(ShelfFixture):
    def setUp(self):
        super().setUp()
        cfg = patch.dict(os.environ, RAG_ENABLED="true", RECOMMEND_LLM_ENABLED="true",
                         LLM_API_KEY="fixture", RECOMMEND_LLM_CANDIDATES="12")
        cfg.start()
        self.addCleanup(cfg.stop)
        self.reader = self.flow.reader
        self.assertEqual(self.flow.borrow().status_code, 200)

    def ai(self):
        return self.flow.client.post(URL + "/rerank?limit=6&batch=0", headers=self.reader)

    @patch("services.llm_service.LLMService.generate")
    def test_explicit_and_separate_cache(self, generate):
        generate.return_value = {"items": [choice(8)]}
        local = self.get().json
        self.assertTrue(local["ai_available"])
        self.assertEqual(local["rerank_status"], "local")
        generate.assert_not_called()
        result = self.ai()
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["rerank_status"], "partial")
        first = result.json["items"][0]
        self.assertEqual(first["reason_source"], "llm")
        self.assertIn("算法", first["reason"])
        self.assertNotIn(first["isbn"], [item["isbn"] for item in local["items"]])
        self.assertEqual(self.ai().json, result.json)
        self.assertEqual(self.get().json, local)
        with patch.dict(os.environ, RECOMMEND_LLM_ENABLED="false"):
            self.assertEqual(self.ai().json["rerank_status"], "disabled")
        generate.assert_called_once()

    @patch("services.llm_service.LLMService.generate")
    def test_another_readers_view_does_not_replace_my_ai_results(self, generate):
        from libraryms.recommendation_events import event
        flow = self.flow
        other = flow.m.normalusr(username="其他读者")
        flow.db.session.add(other)
        flow.db.session.commit()
        other_id, my_id = other.nid, flow.user.nid

        def viewed(_):
            flow.db.session.add(event(other_id, "view", "catalog", isbn="002"))
            flow.db.session.commit()
            return {"items": [choice(8)]}

        generate.side_effect = viewed
        first = self.ai().json
        self.assertEqual(first["rerank_status"], "partial")
        self.assertEqual(self.ai().json, first)
        generate.assert_called_once()
        flow.db.session.add(event(my_id, "collect", "library", isbn="003"))
        flow.db.session.commit()
        self.assertEqual(self.ai().json["rerank_status"], "partial")
        self.assertEqual(generate.call_count, 2)

    @patch("services.llm_service.LLMService.generate")
    def test_inventory_changed_during_request(self, generate):
        def changed(_):
            self.flow.m.bookitem.query.filter_by(isbn="009").one().number = 0
            self.flow.db.session.commit()
            return {"items": [choice(8)]}
        generate.side_effect = changed
        result = self.ai()
        self.assertEqual(result.json["rerank_status"], "changed")
        self.assertNotIn("009", [item["isbn"] for item in result.json["items"]])
        generate.assert_called_once()

    @patch("services.llm_service.LLMService.generate")
    def test_recheck_revocation(self, generate):
        def revoke(_):
            from libraryms.account_security import AccountSecurity
            AccountSecurity.query.filter_by(role="reader").one().version = "revoked"
            self.flow.db.session.commit()
            return {"items": [choice(8)]}
        generate.side_effect = revoke
        self.assertEqual(self.ai().status_code, 401)
        self.assertFalse(self.cache)

    @patch("services.ask_limiter.AskLimiter.slot", side_effect=AskBusy(4))
    def test_busy_and_identity_checks(self, slot):
        self.assertEqual(self.flow.client.post(URL + "/rerank", headers=self.flow.staff).status_code, 403)
        self.assertEqual(self.flow.client.post(URL + "/rerank", headers=self.reader, json={"uid": 1}).status_code, 400)
        response = self.ai()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "4")
        slot.assert_called_once()

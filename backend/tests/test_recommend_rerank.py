import json
import os
import unittest
from unittest.mock import patch

import requests

from recommendation.engine import Recommender
from recommendation.profile import Book
from recommendation.rerank import RerankConfig, personalized_list
from recommendation.signals import ProfileConfig
from test_recommend_selection import choice
from test_recommend_signals import END, event


@patch("requests.post")
class RerankTests(unittest.TestCase):
    def setUp(self):
        self.books = {key: Book("编程", name="趣学算法" + key, author="甲") for key in "abcdef"}
        rows = [event(1, "borrow", 1, "a"), event(2, "borrow", 2, "b", "v"),
                event(3, "borrow", 1, "c", "v")]
        self.model = Recommender.fit(self.books, ["u", "v", "cold"], rows, END, {}, ProfileConfig())
        self.config = RerankConfig(llm_api_key="not-a-key", recommend_llm_candidates=3,
                                   recommend_llm_timeout=7)

    def recommend(self, **options):
        args = dict(uid="u", available=set("abcde"), books=self.books, k=2, use_llm=True, config=self.config)
        return personalized_list(self.model, **{**args, **options})

    def test_one_call_and_candidates_stay_local_until_opt_in(self, post):
        local = self.recommend(use_llm=False)
        self.assertEqual(local.status, "local")
        self.assertEqual([p.hit.isbn for p in local.items], ["b", "c"])
        post.assert_not_called()
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps({"items": [choice(3), choice(1)]})}}]}
        result = self.recommend()
        self.assertEqual(result.status, "reranked")
        self.assertEqual([p.hit.isbn for p in result.items], ["d", "b"])
        post.assert_called_once()
        opts = post.call_args.kwargs
        self.assertEqual(opts["timeout"], 7)
        self.assertEqual(opts["json"]["temperature"], 0)
        data = json.loads(opts["json"]["messages"][1]["content"])
        self.assertEqual(data["count"], 2)
        self.assertEqual([r["title"] for r in data["candidates"]], ["趣学算法b", "趣学算法c", "趣学算法d"])
        self.assertNotIn("not-a-key", str(opts["json"]))

    def test_skip_without_identity_signals_key_or_valid_settings(self, post):
        for options, status in [
            (dict(uid="cold"), "cold_start"),
            (dict(available={"a", "b"}), "insufficient_candidates"),
            (dict(config=RerankConfig()), "missing_key"),
            (dict(config=RerankConfig(llm_api_key="test", rag_enabled=False)), "disabled"),
            (dict(config=RerankConfig(llm_api_key="test", recommend_llm_enabled=False)), "disabled"),
        ]:
            self.assertEqual(self.recommend(**options).status, status)
        with patch.dict(os.environ, RECOMMEND_LLM_CANDIDATES="999"):
            self.assertEqual(self.recommend(config=None).status, "invalid_config")
        with self.assertRaises(ValueError):
            self.recommend(k=0)
        post.assert_not_called()

    def test_timeout_truncation_and_http_errors_preserve_full_fallback(self, post):
        local = self.recommend(use_llm=False)
        post.side_effect = requests.Timeout("private diagnostics")
        timed_out = self.recommend()
        self.assertEqual(timed_out.status, "timeout")
        self.assertEqual(timed_out.items, local.items)
        post.side_effect = None
        post.return_value.status_code = 429
        self.assertEqual(self.recommend().items, local.items)
        post.return_value.status_code = 200
        for finish, body in (("length", "{}"), ("stop", "bad"), ("stop", '{"items":[]}')):
            post.return_value.json.return_value = {"choices": [{"finish_reason": finish,
                                                                 "message": {"content": body}}]}
            self.assertEqual(self.recommend().items, local.items)

    def test_no_candidate_outside_pool_and_no_duplicate_backfill(self, post):
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps({"items": [choice(3)]})}}]}
        result = self.recommend(k=5)
        self.assertEqual(result.status, "partial")
        self.assertEqual([p.hit.isbn for p in result.items], list("dbce"))
        self.assertEqual(self.recommend(available=set()).items, ())

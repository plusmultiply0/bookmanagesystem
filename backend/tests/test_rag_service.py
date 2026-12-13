import json
import os
from unittest import TestCase
from unittest.mock import patch

from schemas.book import SemanticBookResponse
from schemas.rag import AskResponse
from services.llm_service import LLMUnavailable
from services.rag_service import ask


def hit(bid=1, score=0.6):
    return SemanticBookResponse(
        bid=bid, name=f"馆藏{bid}", author="作者", intro="一个探索外星文明的故事",
        type="科幻", number=3, isbn="private-isbn", pubdate=None, price=None, publish=None,
        score=score,
    )


class RagTests(TestCase):
    def setUp(self):
        env = patch.dict(os.environ, LLM_API_KEY="test-only", clear=True)
        env.start()
        self.addCleanup(env.stop)
        for name, target in [
            ("lookup", "services.rag_service.lookup_catalog"),
            ("search", "services.semantic_search_service.get_search_service"),
            ("generate", "services.rag_service.LLMService.generate"),
        ]:
            mock = patch(target)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.lookup.return_value = None
        self.search.return_value.search.return_value = [hit(), hit(2, 0.2)]
        self.item = {"bid": 1, "reason": "适合喜欢星际探索的读者。", "evidence": "探索外星文明"}

    def test_context_only_includes_grounded_public_data(self):
        self.generate.return_value = {"items": [self.item]}
        result = ask(" 推荐科幻小说 ", 2)
        self.search.return_value.search.assert_called_once_with("推荐科幻小说", 2)
        messages = self.generate.call_args.args[0]
        self.assertEqual([m["role"] for m in messages], ["system", "user"])
        catalog = json.loads(messages[1]["content"])["catalog"]
        self.assertEqual([row["bid"] for row in catalog], [1])
        self.assertEqual(set(catalog[0]), {"title", "author", "bid", "category", "intro"})
        self.assertIn(self.item["reason"], result.answer)
        self.assertEqual(result.sources[0].number, 3)
        self.assertFalse(result.fallback)

    def test_direct_query_or_chapter_never_calls_semantic_or_llm(self):
        self.lookup.return_value = AskResponse(answer="可借 3 本", sources=[hit()])
        self.assertIn("3", ask("《馆藏1》库存").answer)
        self.assertIn("无法核实", ask("第三章讲了什么").answer)
        self.search.assert_not_called()
        self.generate.assert_not_called()

    def test_low_relevance_abstains_without_cloud_request(self):
        self.search.return_value.search.return_value = [hit(1, 0.2)]
        self.assertEqual(ask("天气如何").sources, [])
        self.generate.assert_not_called()

    def test_explicit_genre_uses_catalog_categories_before_generation(self):
        unrelated = hit(2, 0.51).model_copy(update={"type": "互联网"})
        self.search.return_value.search.return_value = [hit(), unrelated]
        del os.environ["LLM_API_KEY"]
        specific = ask("我想看一本关于外星文明的科幻小说，有什么推荐？")
        self.assertEqual([source.key for source in specific.sources], [1])
        general = ask("关于技术与社会的书")
        self.assertEqual([source.key for source in general.sources], [1, 2])

    def test_no_key_returns_only_local_matches(self):
        del os.environ["LLM_API_KEY"]
        result = ask("科幻小说")
        self.assertTrue(result.fallback)
        self.assertEqual([row.key for row in result.sources], [1])
        self.generate.assert_not_called()

    def test_invalid_or_disabled_configuration_never_contacts_model(self):
        for settings in ({"RAG_ENABLED": "false"}, {"LLM_TIMEOUT": "invalid"}):
            with self.subTest(settings=settings), patch.dict(os.environ, settings), patch(
                "services.rag_service.logger.warning"
            ):
                self.assertTrue(ask("推理小说").fallback)
        self.generate.assert_not_called()

    def test_only_verified_recommendations_survive(self):
        self.generate.return_value = {"items": [
            dict(self.item, bid=999), dict(self.item, bid=True),
            dict(self.item, evidence="完全虚构的内容"),
            dict(self.item, reason="库存 500 本"), dict(self.item, reason="《虚构的书》"),
            self.item, self.item,
        ]}
        result = ask("好看的科幻小说")
        self.assertEqual([book.key for book in result.sources], [1])
        self.assertEqual(result.answer.count(self.item["reason"]), 1)
        self.assertNotIn("虚构", result.answer)
        self.assertNotIn("库存", result.answer)
        self.assertFalse(result.fallback)

    def test_no_evidence_is_distinct_from_invalid_answer(self):
        self.generate.return_value = {"items": []}
        self.assertEqual(ask("科幻小说").sources, [])
        for invalid in ({}, {"items": [dict(self.item, bid=0)]}, {"items": "not a list"}):
            self.generate.return_value = invalid
            with self.assertLogs("services.rag_service", level="WARNING"):
                result = ask("科幻小说")
            self.assertTrue(result.fallback)
            self.assertEqual([book.key for book in result.sources], [1])

    def test_model_timeout_retains_real_sources(self):
        self.generate.side_effect = LLMUnavailable("timeout")
        with self.assertLogs("services.rag_service", level="WARNING"):
            result = ask("科幻小说")
        self.assertTrue(result.fallback)
        self.assertIn("馆藏1", result.answer)
        self.assertEqual(result.sources[0].number, 3)

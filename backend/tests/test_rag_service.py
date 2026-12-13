import json
import os
from unittest import TestCase
from unittest.mock import patch

from schemas.book import SemanticBookResponse
from schemas.rag import AskResponse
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

    def test_no_key_returns_only_local_matches(self):
        del os.environ["LLM_API_KEY"]
        result = ask("科幻小说")
        self.assertTrue(result.fallback)
        self.assertEqual([row.key for row in result.sources], [1])
        self.generate.assert_not_called()

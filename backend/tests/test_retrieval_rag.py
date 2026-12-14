import os
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from embeddings.books import Book
from schemas.book import HybridBookResponse
from schemas.conversation import ChatRequest, History
from schemas.rag import AskResponse
from services.context_service import Context
from services.rag_config import ChatConfig
from services.rag_service import NO_EVIDENCE, ask
from services.stream_service import stream_turn


def book(bid, name, genre, score=None):
    return HybridBookResponse(**vars(Book(bid, name, type=genre)), rrf_score=.03,
                              vector_score=score, bm25_score=3)


class HybridRagTest(IsolatedAsyncioTestCase):
    def setUp(self):
        env = patch.dict(os.environ, HYBRID_SEARCH_ENABLED="true", RAG_ENABLED="false", clear=True)
        env.start()
        self.addCleanup(env.stop)
        lookup = patch("services.rag_service.lookup_catalog", return_value=None)
        self.direct = lookup.start()
        self.addCleanup(lookup.stop)
        mock = patch("services.hybrid_search_service.get_hybrid_service")
        self.search = mock.start().return_value.search
        self.addCleanup(mock.stop)
        self.search.return_value = [book(1, "三体", "科幻", .51), book(2, "球状闪电", "科幻"),
                                    book(3, "白夜行", "推理", .8)]

    def test_direct_and_category(self):
        self.assertEqual([b.key for b in ask("科幻推荐").sources], [1, 2])
        self.direct.return_value = AskResponse(answer="可借", sources=[])
        self.assertEqual(ask("《三体》库存").answer, "可借")
        self.search.assert_called_once()

    def test_no_evidence(self):
        self.search.return_value = [book(1, "三体", "科幻", .1)]
        self.assertEqual(ask("今天天气如何").answer, NO_EVIDENCE)

    async def test_stream_excludes_previous(self):
        with patch("services.stream_service.resolve", return_value=Context("科幻", exclude={1})):
            events = [e async for e in stream_turn(ChatRequest(question="换一批", top_k=1),
                      History(conversation_id="x", turns=[]), "id", ChatConfig())]
        self.assertEqual(events[-1][0], "done")
        self.assertEqual(events[-1][1].reference_ids, [2])
        self.search.assert_called_once_with("科幻", 2)

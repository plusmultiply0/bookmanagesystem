import json
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from schemas.conversation import ChatRequest, History
from schemas.rag import AskResponse
from services.context_service import Context
from services.llm_service import LLMUnavailable
from services.rag_config import ChatConfig, RagConfig
from services.stream_service import stream_turn
from test_rag_service import hit


class StreamTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.context = Context("科幻")
        self.chunks = []
        self.item = dict(bid=1, reason='适合读者"}。', evidence="探索外星文明")
        self.events = []

        async def generate(*args, **kwargs):
            for chunk in self.chunks:
                if callable(chunk):
                    chunk()
                elif isinstance(chunk, Exception):
                    raise chunk
                else:
                    yield chunk

        mocks = patch.multiple("services.stream_service",
                               resolve=lambda *_: self.context,
                               load_config=lambda: RagConfig(llm_api_key="test-key"),
                               _retrieve=lambda *_: [hit(), hit(2)])
        mocks.start()
        self.addCleanup(mocks.stop)
        mock = patch("services.stream_service.LLMService.stream_generate", generate)
        mock.start()
        self.addCleanup(mock.stop)

    async def run_turn(self):
        history = History(conversation_id="x", turns=[])
        self.events.clear()
        async for event in stream_turn(ChatRequest(question="科幻"), history, "id", ChatConfig()):
            self.events.append(event)
        return self.events[-1]

    async def test_incremental_validation_and_duplicate_filter(self):
        invalid = [dict(self.item, bid=22), dict(self.item, evidence="不存在的文本"),
                   dict(self.item, reason="库存5本")]
        prefix = json.dumps({"items": invalid + [self.item]})[:-2]
        self.chunks = [*prefix, lambda: self.assertEqual(self.events[-1][0], "delta"),
                       ",", json.dumps(self.item), ",", json.dumps(dict(self.item, bid=2)), "]}"]
        name, turn = await self.run_turn()
        self.assertEqual(name, "done")
        self.assertEqual([b.key for b in turn.sources], [1, 2])
        self.assertNotIn("库存", turn.answer)
        self.assertEqual(turn.answer, "".join(d["text"] for e, d in self.events if e == "delta"))

    async def test_fallback_only_before_first_valid_item(self):
        for chunks in [["bad"], ['{"items":[{}]}'], [LLMUnavailable("timeout")]]:
            self.chunks = chunks
            name, turn = await self.run_turn()
            self.assertTrue(turn.fallback)
            self.assertIn("fallback", [e for e, _ in self.events])
        self.chunks = [json.dumps({"items": [self.item]})[:-2], LLMUnavailable("timeout")]
        self.assertEqual((await self.run_turn())[0], "error")
        self.assertNotIn("done", [e for e, _ in self.events])

    async def test_no_evidence_and_direct(self):
        self.chunks = ['{ "items": [ ] }']
        self.assertFalse((await self.run_turn())[1].sources)
        self.context.direct = AskResponse(answer="库存 2", sources=[hit(2)])
        self.assertEqual((await self.run_turn())[1].answer, "库存 2")

    async def test_exclusions_and_rewrite(self):
        self.context.exclude = {1}
        self.context.rewrite = [{"role": "user", "content": "更简单一点"}]
        self.chunks = ['{"query":"科幻入门"}']
        turn = (await self.run_turn())[1]
        self.assertEqual(turn.topic, "科幻入门")
        self.assertEqual(turn.reference_ids, [2])

import asyncio
import json
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx2 as http

from services.llm_service import LLMService, LLMUnavailable
from services.rag_config import RagConfig


class ProviderStreamTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.llm = LLMService(RagConfig(llm_api_key="secret-test"))
        self.body = ': heartbeat\r\n\r\ndata: {"choices":[{"delta":{"reasoning_content":"skip"}}]}\n\n' \
                    'data: {"choices":[{"delta":{"content":"中文"}}]}\n\n' \
                    'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n' \
                    'data: {"choices":[],"usage":{"total_tokens":10}}\n\ndata: [DONE]\n\n'

    async def collect(self, body, status=200, stream=True):
        def handle(request):
            self.payload = json.loads(request.content)
            if isinstance(body, Exception):
                raise body
            return http.Response(status, text=body)
        client = http.AsyncClient(transport=http.MockTransport(handle))
        with patch.object(http, "AsyncClient", return_value=client):
            return [s async for s in self.llm.stream_generate([], 5, stream=stream)]

    async def test_only_content_and_stop(self):
        self.assertEqual(await self.collect(self.body), ["中文"])
        self.assertTrue(self.payload["stream"])
        self.assertEqual(self.payload["thinking"]["type"], "disabled")

    async def test_invalid_and_interrupted_responses(self):
        for body, status in [(self.body.split("[DONE]")[0], 200), ("data: [DONE]", 200),
                             (self.body.replace("stop", "length"), 200), ("data: secret-test", 200),
                             ("secret-test", 401), (http.ReadTimeout("secret-test"), 200)]:
            with self.assertRaises(LLMUnavailable) as caught:
                await self.collect(body, status)
            self.assertNotIn("secret-test", str(caught.exception))

    async def test_nonstream_option(self):
        body = '{"choices":[{"finish_reason":"stop","message":{"content":"{}"}}]}'
        self.assertEqual(await self.collect(body, stream=False), ["{}"])
        self.assertFalse(self.payload["stream"])

    async def test_early_close_releases_client(self):
        client = http.AsyncClient(transport=http.MockTransport(lambda _: http.Response(200, text=self.body)))
        with patch.object(http, "AsyncClient", return_value=client):
            iterator = self.llm.stream_generate([], 5)
            self.assertEqual(await anext(iterator), "中文")
            await iterator.aclose()
            self.assertTrue(client.is_closed)

    async def test_deadline_covers_silent_provider(self):
        async def delayed(*args):
            await asyncio.sleep(5)
            yield "late"

        with patch.object(self.llm, "_request", delayed):
            with self.assertRaisesRegex(LLMUnavailable, "timeout"):
                await anext(self.llm.stream_generate([], 0.01))

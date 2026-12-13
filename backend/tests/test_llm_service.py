import json
from unittest import TestCase
from unittest.mock import patch

import requests

from services.llm_service import LLMService, LLMUnavailable
from services.rag_config import RagConfig


def completion(content, finish="stop"):
    return {
        "choices": [{"message": {"content": content}, "finish_reason": finish}],
        "usage": {"total_tokens": 81},
    }


@patch("requests.post")
class LLMServiceTests(TestCase):
    def setUp(self):
        self.service = LLMService(RagConfig(llm_api_key="test-secret"))
        self.messages = [{"role": "user", "content": "私人测试问题"}]

    def test_json_request_and_safe_metrics(self, post):
        post.return_value.status_code = 200
        data = {"items": [{"bid": 2, "reason": "科幻小说"}]}
        post.return_value.json.return_value = completion(json.dumps(data))
        with self.assertLogs("services.llm_service", level="INFO") as logs:
            self.assertEqual(self.service.generate(self.messages), data)
        url = post.call_args.args[0]
        kwargs = post.call_args.kwargs
        self.assertEqual(url, "https://api.deepseek.com/chat/completions")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-secret")
        self.assertFalse(kwargs["allow_redirects"])
        self.assertEqual(kwargs["json"]["thinking"], {"type": "disabled"})
        self.assertEqual(kwargs["json"]["messages"], self.messages)
        self.assertEqual(kwargs["timeout"], 30)
        self.assertIn("total_tokens=81", logs.output[0])
        self.assertNotIn("test-secret", logs.output[0])
        self.assertNotIn("私人测试问题", logs.output[0])

    def test_openai_compatible_options(self, post):
        config = RagConfig(llm_api_key="test", llm_provider="openai-compatible",
                           llm_base_url="https://example.org/v1", llm_model="alt")
        post.return_value.status_code = 200
        post.return_value.json.return_value = completion("{}")
        LLMService(config).generate(self.messages)
        self.assertEqual(post.call_args.args[0], "https://example.org/v1/chat/completions")
        self.assertNotIn("thinking", post.call_args.kwargs["json"])

    def test_missing_credentials_never_send_requests(self, post):
        with self.assertRaises(LLMUnavailable):
            LLMService(RagConfig()).generate(self.messages)
        post.assert_not_called()

    def test_network_and_quota_errors(self, post):
        for status in (302, 401, 402, 429, 500):
            post.return_value.status_code = status
            with self.subTest(status=status), self.assertRaises(LLMUnavailable):
                self.service.generate(self.messages)
        for error in (requests.Timeout, requests.ConnectionError):
            post.side_effect = error("test-secret")
            with self.assertRaises(LLMUnavailable) as caught:
                self.service.generate(self.messages)
            self.assertNotIn("test-secret", str(caught.exception))

    def test_incomplete_or_invalid_content(self, post):
        post.return_value.status_code = 200
        for body in [None, {}, {"choices": []}, completion(" "), completion("[]"), completion("{}", "length")]:
            post.return_value.json.return_value = body
            with self.subTest(body=body), self.assertRaises(LLMUnavailable):
                self.service.generate(self.messages)

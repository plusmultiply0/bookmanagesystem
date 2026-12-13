import os
from unittest import TestCase
from unittest.mock import patch

from services.rag_config import RagConfig


class RagConfigTests(TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_defaults_are_local_only(self):
        config = RagConfig.from_env()
        self.assertFalse(config.can_generate)
        self.assertEqual(config.rag_top_k, 5)
        self.assertEqual(config.llm_timeout, 30)

    @patch.dict(os.environ, LLM_API_KEY="example-secret", LLM_BASE_URL="http://localhost:8000/v1/",
                LLM_PROVIDER="openai-compatible", RAG_TOP_K="3", clear=True)
    def test_environment_and_disable_switch(self):
        config = RagConfig.from_env()
        self.assertTrue(config.can_generate)
        self.assertEqual(config.llm_base_url, "http://localhost:8000/v1")
        self.assertEqual(config.rag_top_k, 3)
        self.assertNotIn("example-secret", repr(config))
        os.environ["RAG_ENABLED"] = "false"
        self.assertFalse(RagConfig.from_env().can_generate)

    def test_rejects_bad_settings(self):
        for options in [
            {"rag_top_k": 0}, {"rag_min_score": 2}, {"llm_timeout": -1},
            {"llm_base_url": "http://example.org"}, {"llm_base_url": "https://key@host/v1"},
        ]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                RagConfig(**options)

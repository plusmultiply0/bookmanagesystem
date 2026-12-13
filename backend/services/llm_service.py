"""单轮 Chat Completions 客户端。日志只记录耗时、用量和状态。"""

import json
import logging
from time import perf_counter

from services.rag_config import RagConfig


logger = logging.getLogger(__name__)


class LLMUnavailable(Exception):
    """调用方可安全降级到本地书单。"""


class LLMService:
    def __init__(self, config: RagConfig):
        self.config = config

    def generate(self, messages: list[dict[str, str]]) -> dict:
        cfg = self.config
        if not cfg.can_generate:
            raise LLMUnavailable("disabled")
        try:
            import requests
        except ImportError:
            raise LLMUnavailable("missing_client") from None

        payload = {
            "model": cfg.llm_model,
            "messages": messages,
            "temperature": cfg.llm_temperature,
            "max_tokens": cfg.llm_max_tokens,
            "response_format": {"type": "json_object"},
            "stream": False,
        }
        if cfg.llm_provider == "deepseek":
            payload["thinking"] = {"type": "disabled"}

        started = perf_counter()
        tokens = None
        status = None
        try:
            response = requests.post(
                f"{cfg.llm_base_url}/chat/completions",
                headers={"Authorization": f"Bearer {cfg.llm_api_key.get_secret_value().strip()}"},
                json=payload,
                timeout=cfg.llm_timeout,
                allow_redirects=False,
            )
            status = response.status_code
            if status != 200:
                raise LLMUnavailable(f"http_{status}")
            body = response.json()
            usage = body.get("usage") or {}
            if isinstance(usage, dict) and isinstance(usage.get("total_tokens"), int):
                tokens = usage["total_tokens"]
            choice = body["choices"][0]
            if choice.get("finish_reason") != "stop":
                raise LLMUnavailable("incomplete")
            data = json.loads(choice["message"]["content"])
            if not isinstance(data, dict):
                raise LLMUnavailable("invalid_json")
            return data
        except requests.Timeout:
            raise LLMUnavailable("timeout") from None
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, AttributeError):
            # 不透传供应商响应或请求头，避免密钥或用户问题出现在错误信息中。
            raise LLMUnavailable("request_or_response_error") from None
        finally:
            logger.info("LLM status=%s duration_ms=%.1f total_tokens=%s",
                        status, (perf_counter() - started) * 1000, tokens)

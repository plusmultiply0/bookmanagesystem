"""Chat Completions 客户端。日志只记录耗时、用量和状态。"""

import asyncio
import json
from contextlib import aclosing
import logging
from time import perf_counter

from services.rag_config import RagConfig


logger = logging.getLogger(__name__)


class LLMUnavailable(Exception):
    """调用方可安全降级到本地书单。"""


class LLMService:
    def __init__(self, config: RagConfig):
        self.config = config

    def _payload(self, messages, stream):
        cfg = self.config
        if not cfg.can_generate:
            raise LLMUnavailable("disabled")
        payload = {
            "model": cfg.llm_model,
            "messages": messages,
            "temperature": cfg.llm_temperature,
            "max_tokens": cfg.llm_max_tokens,
            "response_format": {"type": "json_object"},
            "stream": stream,
        }
        if cfg.llm_provider == "deepseek":
            payload["thinking"] = {"type": "disabled"}
        return payload

    async def stream_generate(self, messages, timeout: float, *, stream=True):
        """只输出正文增量。网络中断、截断或缺失结束标记都不能算作成功。"""
        deadline = perf_counter() + timeout
        async with aclosing(self._request(messages, timeout, stream)) as iterator:
            while True:
                try:
                    chunk = await asyncio.wait_for(anext(iterator), deadline - perf_counter())
                except StopAsyncIteration:
                    return
                except asyncio.TimeoutError:
                    raise LLMUnavailable("timeout") from None
                yield chunk

    async def _request(self, messages, timeout, stream):
        cfg = self.config
        payload = self._payload(messages, stream)
        try:
            import httpx2 as http
        except ImportError:
            raise LLMUnavailable("missing_client") from None

        started = perf_counter()
        first_ms = status = tokens = None
        stopped = False
        try:
            async with http.AsyncClient(timeout=timeout, follow_redirects=False) as client:
                async with client.stream(
                    "POST", f"{cfg.llm_base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {cfg.llm_api_key.get_secret_value().strip()}"},
                    json=payload,
                ) as response:
                    status = response.status_code
                    if status != 200:
                        raise LLMUnavailable(f"http_{status}")
                    if not stream:
                        body = json.loads(await response.aread())
                        choice = body["choices"][0]
                        if choice["finish_reason"] != "stop":
                            raise LLMUnavailable("incomplete")
                        content = choice["message"]["content"]
                        if not isinstance(content, str):
                            raise LLMUnavailable("invalid_content")
                        yield content
                        return

                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            if stopped:
                                return
                            break
                        body = json.loads(data)
                        if "error" in body:
                            raise LLMUnavailable("provider_error")
                        usage = body.get("usage") or {}
                        if isinstance(usage.get("total_tokens"), int):
                            tokens = usage["total_tokens"]
                        if not body["choices"]:
                            continue
                        choice = body["choices"][0]
                        finish = choice.get("finish_reason")
                        if stopped or finish not in (None, "stop"):
                            raise LLMUnavailable("incomplete")
                        stopped = finish == "stop"
                        text = choice["delta"].get("content")
                        if text:
                            if not isinstance(text, str):
                                raise LLMUnavailable("invalid_content")
                            if first_ms is None:
                                first_ms = round((perf_counter() - started) * 1000, 1)
                            yield text
                    raise LLMUnavailable("incomplete")
        except http.TimeoutException:
            raise LLMUnavailable("timeout") from None
        except (http.HTTPError, OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise LLMUnavailable("request_or_response_error") from None
        finally:
            logger.info("LLM stream status=%s first_ms=%s duration_ms=%.1f total_tokens=%s",
                        status, first_ms, (perf_counter() - started) * 1000, tokens)

    def generate(self, messages: list[dict[str, str]]) -> dict:
        cfg = self.config
        payload = self._payload(messages, False)
        try:
            import requests
        except ImportError:
            raise LLMUnavailable("missing_client") from None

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

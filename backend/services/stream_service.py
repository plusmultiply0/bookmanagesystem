"""问答事件生成。模型的 JSON 仅在服务端解析，前端只收到已核实的引用。"""

import asyncio
import json
import re
from contextlib import aclosing

from prompts.book_qa import book_messages
from schemas.conversation import ChatRequest, History
from schemas.rag import AskResponse
from services.context_service import resolve
from services.llm_service import LLMService, LLMUnavailable
from services.rag_config import ChatConfig
from services.rag_service import NO_EVIDENCE, _local_list, _retrieve, load_config, validate_item


class ItemParser:
    """增量解码 items 数组，字符串中的括号、转义及分片交由 JSON 解码器处理。"""
    def __init__(self):
        self.decoder = json.JSONDecoder()
        self.buffer = ""
        self.offset = 0
        self.count = 0

    def feed(self, chunk):
        self.buffer += chunk
        if len(self.buffer) > 65536:
            raise LLMUnavailable("oversized_response")
        while True:
            prefix = r"\s*,\s*" if self.count else r'^\s*\{\s*"items"\s*:\s*\[\s*'
            match = re.match(prefix, self.buffer[self.offset:])
            if not match:
                break
            try:
                item, end = self.decoder.raw_decode(self.buffer, self.offset + match.end())
            except json.JSONDecodeError:
                break
            except (ValueError, RecursionError):
                raise LLMUnavailable("invalid_item") from None
            if not isinstance(item, dict) or self.count >= 20:
                raise LLMUnavailable("invalid_item")
            self.count += 1
            self.offset = end
            yield item

    def finish(self):
        suffix = r"\s*\]\s*\}\s*" if self.count else r'\s*\{\s*"items"\s*:\s*\[\s*\]\s*\}\s*'
        if not re.fullmatch(suffix, self.buffer[self.offset:]):
            raise LLMUnavailable("invalid_json")


async def _rewrite(llm, ctx, config):
    try:
        async with aclosing(llm.stream_generate(ctx.rewrite, config.llm_timeout, stream=False)) as chunks:
            data = json.loads(await anext(chunks))
        query = data.get("query") if isinstance(data, dict) else None
        if isinstance(query, str) and 0 < len(query.strip()) <= 500:
            ctx.query = query.strip()
    except (LLMUnavailable, ValueError, StopAsyncIteration, RecursionError):
        pass  # 保留本地拼接好的独立检索句。


async def stream_turn(request: ChatRequest, history: History, request_id: str, settings: ChatConfig):
    config = load_config()
    limit = request.top_k or config.rag_top_k
    yield "status", {"text": "正在理解问题"}
    ctx = await asyncio.to_thread(resolve, history, request.question, limit, settings.chat_max_context_chars)
    result = ctx.direct
    if result is None:
        llm = LLMService(config)
        if ctx.rewrite and config.can_generate:
            yield "status", {"text": "正在结合上文整理阅读偏好"}
            await _rewrite(llm, ctx, config)
        yield "status", {"text": "正在检索馆藏"}
        candidates = await asyncio.to_thread(_retrieve, ctx.query, limit + len(ctx.exclude), config.rag_min_score)
        books = [b for b in candidates if b.key not in ctx.exclude][:limit]
        if not books:
            result = AskResponse(answer=NO_EVIDENCE, sources=[])
        elif not config.can_generate:
            result = _local_list(books)
        else:
            yield "status", {"text": "正在生成并核对推荐理由"}
            catalog = {book.key: book for book in books}
            parser = ItemParser()
            lines, sources = [], []
            try:
                async with aclosing(llm.stream_generate(
                    book_messages(ctx.query, books), settings.llm_stream_timeout,
                    stream=settings.llm_stream_enabled,
                )) as chunks:
                    async for chunk in chunks:
                        for raw in parser.feed(chunk):
                            validated = validate_item(raw, catalog, len(sources) + 1)
                            if not validated:
                                continue
                            book, line = validated
                            sources.append(book)
                            lines.append(line)
                            yield "sources", {"books": list(sources)}
                            yield "delta", {"text": ("\n\n" if len(lines) > 1 else "") + line}
                parser.finish()
                if parser.count and not sources:
                    raise LLMUnavailable("invalid_sources")
            except LLMUnavailable:
                if sources:
                    yield "error", {"message": "生成中断，已显示部分结果。本轮未保存，请重试。"}
                    return
                result = _local_list(books)
            else:
                if sources:
                    result = AskResponse(answer="\n\n".join(lines), sources=sources)
                    yield "done", ctx.complete(request.question, request_id, result)
                    return
                result = AskResponse(answer=NO_EVIDENCE, sources=[])

    if result.fallback:
        yield "fallback", {"text": "本次使用本地馆藏检索"}
    yield "sources", {"books": result.sources}
    yield "delta", {"text": result.answer}
    yield "done", ctx.complete(request.question, request_id, result)

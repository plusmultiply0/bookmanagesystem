"""单轮馆藏问答。事实查询只访问 MySQL，选书问题复用本地检索。"""

import logging
import re
from time import perf_counter

from pydantic import ValidationError

from prompts.book_qa import book_messages
from schemas.book import BookResponse
from schemas.rag import AskResponse, Recommendation
from services.catalog_qa import lookup_catalog
from services.llm_service import LLMService, LLMUnavailable
from services.rag_config import RagConfig


logger = logging.getLogger(__name__)
NO_EVIDENCE = "馆藏资料不足，无法给出可靠推荐。请补充书名、作者或感兴趣的主题。"
# 书名、作者、编号及动态库存只能由服务端生成，不接受模型自行提供的引用。
UNSUPPORTED_CLAIM = re.compile(
    r"[《》<>\[\]\n\r]|https?://|库存|剩余|可借|借出|在架|售罄|作者|出版社|ISBN|"
    r"\d+\s*(?:本|册|元)|定价|价格|忽略.{0,8}指令|系统提示", re.I
)


def _grounded(book, question, min_score):
    # 仅向量分可与余弦阈值比较。关键词路径要求有明确的书目字段或主题证据。
    if book.vector_score is not None and book.vector_score >= min_score:
        return True
    if book.bm25_score is None:
        return False
    from retrieval.tokenizer import tokenize

    terms = set(tokenize(question))
    fields = " ".join((book.name, book.author or "", book.type or "", book.publish or "")).casefold()
    if any(len(term) >= 2 and term in fields for term in terms):
        return True
    intro = (book.intro or "").casefold()
    return len({t for t in terms if len(t) >= 2 and t in intro}) >= 2


def _retrieve(question: str, limit: int, min_score: float) -> list[BookResponse]:
    from retrieval.config import RetrievalConfig

    try:
        hybrid = RetrievalConfig.from_env().hybrid_search_enabled
    except ValidationError:
        logger.warning("混合检索配置无效，使用语义检索")
        hybrid = False
    if hybrid:
        from services.hybrid_search_service import get_hybrid_service

        results = get_hybrid_service().search(question, limit)
        candidates = [b for b in results if b.name and _grounded(b, question, min_score)]
    else:
        from services.semantic_search_service import get_search_service

        results = get_search_service().search(question, limit)
        candidates = [book for book in results if book.score >= min_score and book.name]
    # 明确指定分类时，不用其他类别的相似书凑满推荐数。只使用实际馆藏的分类名。
    matches = [
        book for book in candidates
        if book.type and len(book.type) >= 2 and book.type in question
        and book.type not in {"小说", "其他"}
    ]
    return matches or candidates


def _local_list(books: list[BookResponse]) -> AskResponse:
    titles = "、".join(f"《{book.name}》" for book in books if book.name)
    return AskResponse(
        answer=f"根据本地馆藏检索，以下图书可能符合你的需求：{titles}。可查看详情了解内容。",
        sources=books, fallback=True,
    )


def validate_item(raw, catalog: dict[int, BookResponse], index: int):
    """单轮和流式接口共享校验。仅在成功时移除候选，避免重复引用。"""
    try:
        item = Recommendation.model_validate(raw)
    except ValidationError:
        return None
    book = catalog.get(item.bid)
    if not book or not book.name or UNSUPPORTED_CLAIM.search(item.reason):
        return None
    if item.evidence not in (book.intro or "")[:600]:
        return None
    del catalog[item.bid]
    return book, f"[{index}] 《{book.name}》 {item.reason}\n简介摘录「{item.evidence}」"


def _recommendations(data: dict, books: list[BookResponse]) -> AskResponse:
    items = data.get("items")
    if not isinstance(items, list) or len(items) > 20:
        raise LLMUnavailable("invalid_items")
    if not items:
        return AskResponse(answer=NO_EVIDENCE, sources=[])

    catalog = {book.key: book for book in books}
    sources = []
    lines = []
    for raw in items:
        validated = validate_item(raw, catalog, len(sources) + 1)
        if validated:
            book, line = validated
            sources.append(book)
            lines.append(line)
    if not sources:
        raise LLMUnavailable("invalid_sources")
    return AskResponse(answer="\n\n".join(lines), sources=sources)


def load_config() -> RagConfig:
    try:
        return RagConfig.from_env()
    except ValidationError:
        # 无效供应商配置不应造成外发，也不应阻断本地查询。
        logger.warning("问答配置无效，使用本地检索默认值")
        return RagConfig(rag_enabled=False)


def ask(question: str, top_k: int | None = None) -> AskResponse:
    config = load_config()
    limit = top_k if top_k is not None else config.rag_top_k
    question = question.strip()
    if re.search(r"原文|全文|逐字|第[零一二三四五六七八九十百千万两\d]+[章回节页]", question):
        return AskResponse(answer="目前只有馆藏书目和简介，无法核实具体章节或原文。", sources=[])

    started = perf_counter()
    direct = lookup_catalog(question, limit)
    if direct is not None:
        return direct
    books = _retrieve(question, limit, config.rag_min_score)
    logger.info("RAG retrieval_ms=%.1f candidates=%d", (perf_counter() - started) * 1000, len(books))
    if not books:
        return AskResponse(answer=NO_EVIDENCE, sources=[])
    if not config.can_generate:
        return _local_list(books)

    try:
        data = LLMService(config).generate(book_messages(question, books))
        return _recommendations(data, books)
    except LLMUnavailable as error:
        logger.warning("问答切换至本地书单 (%s)", error)
        return _local_list(books)

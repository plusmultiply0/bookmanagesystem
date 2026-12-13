"""馆藏事实直接查询正式书目，不由生成模型推测。"""

import re

from sqlalchemy import func

from schemas.book import BookResponse
from schemas.rag import AskResponse


_RECOMMEND = re.compile(r"推荐|类似|相似|同类|像.+一样|哪些书|几本.*(?:小说|读物)")
_ISBN = re.compile(r"(?<!\d)(?:\d[-\s]?){9}(?:(?:\d[-\s]?){3})?[\dX](?!\d)", re.I)
_FACT = re.compile(
    r"库存|剩余|还剩|剩几本|还有几本|有多少本|可借|能借|借到|可以借|有货|"
    r"作者|谁写|出版社|出版日期|书号|ISBN|简介|讲了?什么|主要内容|价格|多少钱",
    re.I,
)


def _description(book: BookResponse, question: str) -> str:
    stock = "库存未知" if book.number is None else f"库存 {book.number} 本"
    parts = [f"《{book.name or '未命名'}》", f"作者：{book.author or '未登记'}", stock]
    for label, pattern, value in (
        ("ISBN", "ISBN|书号", book.isbn),
        ("出版社", "出版社", book.publish),
        ("出版日期", "出版日期", book.pubdate),
        ("价格", "价格|多少钱", book.price),
        ("简介", "简介|介绍|讲了?什么|主要内容", book.intro),
    ):
        if re.search(pattern, question, re.I):
            parts.append(f"{label}：{value or '未登记'}")
    return "，".join(parts)


def lookup_catalog(question: str, top_k: int) -> AskResponse | None:
    """明确的查书请求未命中时给出提示，开放式问题由上层继续检索。"""
    question = question.strip().rstrip("？?。！!")
    if _RECOMMEND.search(question):
        return None

    from services import book_service

    table = book_service.bookitem
    title = re.search(r"《([^《》]+)》", question)
    isbn = _ISBN.search(question)
    if isbn:
        code = re.sub(r"[-\s]", "", isbn.group()).upper()
        stored = func.replace(func.replace(table.isbn, "-", ""), " ", "")
        condition = func.upper(stored) == code
    elif title:
        condition = table.name == title.group(1).strip()
    else:
        # 仅去除常见问句前后缀，不用包含匹配把其他版本的库存算进来。
        name = re.sub(r"^(?:请问|请帮我查一下|帮我查一下|介绍一下|介绍|查询)?\s*"
                      r"(?:图书馆|馆里|这里)?(?:有没有|有|能借到|可以借|想借)?\s*", "", question)
        name = re.sub(r"(?:这本书)?(?:的|还|现在|目前|是|有|能|可以)*"
                      rf"(?:{_FACT.pattern}).*$", "", name, flags=re.I)
        name = name.rstrip("吗呢，, ")
        if not name:
            return AskResponse(answer="请提供完整书名或 ISBN，以便核实馆藏。", sources=[])
        condition = table.name == name

    with book_service.flask_app.app_context():
        rows = table.query.filter(condition).order_by(table.bid).limit(top_k).all()
        sources = [BookResponse.model_validate(row) for row in rows]
    if not sources:
        if not (title or isbn or _FACT.search(question)):
            return None
        return AskResponse(answer="未找到对应的正式馆藏，请核对完整书名或 ISBN。", sources=[])
    return AskResponse(
        answer="\n".join(_description(book, question) for book in sources),
        sources=sources,
    )

"""读取正式书目，生成用于语义检索的稳定文本。"""

from dataclasses import dataclass


# 编辑检测与向量文本共用字段范围，库存、价格和出版日期由查询实时读取。
INDEX_FIELDS = {
    "name": "书名", "author": "作者", "type": "分类", "publish": "出版社", "intro": "简介",
}


@dataclass(frozen=True)
class Book:
    bid: int
    name: str | None = None
    author: str | None = None
    type: str | None = None
    publish: str | None = None
    intro: str | None = None
    isbn: str | None = None
    price: str | None = None
    number: int | None = None
    pubdate: str | None = None

    @property
    def text(self) -> str:
        # 关键信息放在长简介之前，避免模型截断时丢失书名等字段。
        lines = []
        for field, label in INDEX_FIELDS.items():
            cleaned = " ".join((getattr(self, field) or "").split())
            if cleaned:
                lines.append(f"{label}：{cleaned}")
        return "\n".join(lines)


def load_books() -> list[Book]:
    """调用前由入口加载 .env。只查询 bookitem，排除待审核的新书。"""
    from flask import current_app, has_app_context
    from libraryms import app
    from libraryms.models import bookitem

    # 初始化命令可能绑定到独立应用，每次读取都使用该应用的新会话。
    with (current_app if has_app_context() else app).app_context():
        rows = bookitem.query.with_entities(
            bookitem.bid,
            bookitem.name,
            bookitem.author,
            bookitem.type,
            bookitem.publish,
            bookitem.intro,
            bookitem.isbn,
            bookitem.price,
            bookitem.number,
            bookitem.pubdate,
        ).order_by(bookitem.bid)
        return [Book(**row._mapping) for row in rows]

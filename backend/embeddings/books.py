"""读取正式书目，生成用于语义检索的稳定文本。"""

from dataclasses import dataclass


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
        fields = (
            ("书名", self.name),
            ("作者", self.author),
            ("分类", self.type),
            ("出版社", self.publish),
            ("简介", self.intro),
        )
        lines = []
        for label, value in fields:
            cleaned = " ".join((value or "").split())
            if cleaned:
                lines.append(f"{label}：{cleaned}")
        return "\n".join(lines)


def load_books() -> list[Book]:
    """调用前由入口加载 .env。只查询 bookitem，排除待审核的新书。"""
    from libraryms import app
    from libraryms.models import bookitem

    with app.app_context():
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

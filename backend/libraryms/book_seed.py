"""从本地初始化文件增补馆藏，事务由调用方统一提交。"""

from libraryms import db
from libraryms.models import bookitem, booknewitem
from scripts.book_import.export import PICS, book_errors, cover_bytes, read
from scripts.book_import.preview import DEFAULT_DIR, isbn13, key

BOOKS_FILE = DEFAULT_DIR / "books.json"


def load_books():
    books = read(BOOKS_FILE)
    if not isinstance(books, list):
        raise ValueError("books.json 顶层应为图书数组")
    for index, book in enumerate(books, 1):
        errors = book_errors(book)
        if errors:
            raise ValueError(f"第 {index} 条书目 " + "，".join(errors))
        filename = book["isbn"] + ".jpg"
        try:
            cover_bytes(PICS / filename)
        except ValueError as exc:
            raise ValueError(f"第 {index} 条书目 {filename} {exc}") from exc
    return books


def add_missing_books(books, *, dry_run=False):
    """同时对照正式馆藏和待审书目，保留已有库存及其他字段。"""
    codes, names = set(), set()
    for model in (bookitem, booknewitem):
        query = db.session.query(model.isbn, model.name)
        if not dry_run:
            # MySQL 初始化可能同时执行。锁定两张表的现有记录后再判重。
            query = query.with_for_update()
        for code, name in query:
            codes.add(isbn13(code))
            names.add(key(name))

    new = []
    for book in books:
        code, name = book["isbn"], key(book["name"])
        if code in codes or name in names:
            continue
        codes.add(code)
        names.add(name)
        new.append(book)

    if new and not dry_run:
        db.session.execute(bookitem.__table__.insert(), new)
    return len(new)

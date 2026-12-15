"""旧看板、读者画像和排行共享相同的流水及馆藏映射。"""
from collections import Counter, defaultdict

from libraryms import db
from libraryms.loan_ledger import catalog_for, linked, owned
from libraryms.loan_policy import clock, overdue_days
from libraryms.loan_service import book_details
from libraryms.models import bookitem, bookCollect, bookBorrow, bookBorrowHistory, bookDefaultRecord


def borrow_ranking():
    pairs = linked(bookBorrowHistory).order_by(bookBorrowHistory.id).all()
    counts = Counter(book for book in catalog_for(pairs) if book)
    return [dict(book_details(book), value=n) for book, n in counts.most_common(10)]


def collection_ranking():
    rows = (db.session.query(bookitem, db.func.count(bookCollect.id))
            .join(bookCollect, bookCollect.isbn == bookitem.isbn)
            .group_by(bookitem.bid).order_by(db.func.count(bookCollect.id).desc(), bookitem.bid).limit(10))
    return [dict(book_details(book), value=count) for book, count in rows]


def categories(reader):
    pairs = owned(bookBorrowHistory, reader).all()
    tags = Counter(book.type for book in catalog_for(pairs) if book and book.type)
    saved = (db.session.query(bookitem.type).join(bookCollect, bookitem.isbn == bookCollect.isbn)
             .filter(bookCollect.username == reader.username))
    tags.update(tag for tag, in saved if tag)
    return tags


def activity():
    """为管理端每笔历史最多匹配一条在借记录，兼容未迁移的模拟样本。"""
    history = linked(bookBorrowHistory).order_by(bookBorrowHistory.id.desc()).all()
    active = linked(bookBorrow).all()
    bills = {entry.loan_id: bill for bill, entry in linked(bookDefaultRecord) if entry}
    current = {entry.loan_id: row for row, entry in active if entry}
    legacy = defaultdict(list)
    for row, entry in active:
        if not entry:
            legacy[row.borrowusr, row.name, row.borrowdate].append(row)
    used = set()
    now = clock()
    for (row, entry), book in zip(history, catalog_for(history)):
        if entry:
            item = current.get(entry.loan_id)
            bill = bills.get(entry.loan_id)
        else:
            candidates = legacy[row.borrowusr, row.name, row.borrowdate]
            item = candidates.pop() if not row.returndate and len(candidates) == 1 else None
            bill = None
        if item:
            used.add(item.id)
        yield row, item, entry, book, overdue_days(entry, bill, now)
    for (row, entry), book in zip(active, catalog_for(active)):
        if row.id not in used:
            yield row, row, entry, book, overdue_days(entry, bills.get(entry.loan_id) if entry else None, now)

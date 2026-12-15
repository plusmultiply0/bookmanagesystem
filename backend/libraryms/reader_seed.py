"""将已验证的模拟批次写入当前事务，由初始化命令或隔离演示站统一提交。"""

from datetime import datetime
import json

from libraryms import db
from libraryms.models import (SimulationBatch, SimulationEvent, adminusr, bookBorrow,
                              bookBorrowHistory, bookCollect, bookDefaultRecord, bookitem,
                              normalusr, usrinfo)
from scripts.reader_simulation.inputs import BOOK_FIELDS


def timestamp(value):
    return str(int(datetime.fromisoformat(value).timestamp() * 1000)) if value else None


def insert(model, rows):
    if rows:
        db.session.execute(model.__table__.insert(), rows)


def apply_batch(batch):
    """同批次重跑不扣库存。不同批次、重名读者、馆藏或库存变化均拒绝合并。"""
    batch_id = batch.manifest["batch_id"]
    digest = batch.manifest["sha256"]["events.jsonl"]
    previous = SimulationBatch.query.with_for_update().first()
    if previous:
        if (previous.batch_id, previous.events_sha256) == (batch_id, digest):
            return False
        raise ValueError("库中已有其他模拟批次，请使用独立的初始化库")

    books = bookitem.query.with_for_update().all()
    if len(books) != len(batch.books) or {b.isbn for b in books} != batch.books.keys():
        raise ValueError("馆藏 ISBN 与模拟批次不一致，请检查本地 books.json")
    for book in books:
        if any(getattr(book, k) != batch.books[book.isbn][k] for k in BOOK_FIELDS):
            raise ValueError(f"图书 {book.isbn} 的书目或可借库存与模拟起点不符")
    for column in (normalusr.username, adminusr.username, usrinfo.username, bookCollect.username,
                   bookBorrow.borrowusr, bookBorrowHistory.borrowusr, bookDefaultRecord.borrowusr):
        if db.session.query(column).filter(column.in_(list(batch.users))).first():
            raise ValueError("模拟读者编号与现有账号或记录冲突")

    insert(SimulationBatch, [dict(id=1, batch_id=batch_id, events_sha256=digest)])
    for book in books:
        book.number = batch.state["available"][book.isbn]
    insert(normalusr, [dict(username=uid) for uid in batch.users])
    insert(usrinfo, [dict(username=uid, intro=u["group"] + " · " + u["activity"])
                     for uid, u in batch.users.items()])
    insert(bookCollect, [dict(username=c["user_id"], isbn=c["isbn"])
                         for c in batch.state["collections"]])
    history, defaults, active = [], [], []
    for loan in batch.loans:
        common = dict(name=batch.books[loan["isbn"]]["name"], borrowusr=loan["user_id"],
                      borrowdate=loan["borrowed_at"][:10])
        closed = loan["status"] == "returned"
        pending = loan["status"] == "pending"
        history.append(dict(common, returndate=(loan["returned_at"] or "")[:10]))
        defaults.append(dict(common, shouldreturndate=loan["due"], number=1, ispayfine=0,
                             isreturnbook=int(closed), borrowtimestamp=timestamp(loan["borrowed_at"]),
                             returntimestamp=timestamp(loan["returned_at"])))
        if not closed:
            active.append(dict(common, shouldreturndate=loan["due"], borrownum=int(not pending),
                               ischecking=int(pending), returnnum=int(pending)))
    insert(bookBorrowHistory, history)
    insert(bookDefaultRecord, defaults)
    insert(bookBorrow, active)
    # 限制每批写入的内存占用，所有分块和库存仍共享一个事务。
    for start in range(0, len(batch.events), 500):
        insert(SimulationEvent, [
            dict(event_id=e["event_id"], user_id=e["user_id"], action=e["action"],
                 payload=json.dumps(e, ensure_ascii=False, separators=(",", ":")))
            for e in batch.events[start:start + 500]
        ])
    return True

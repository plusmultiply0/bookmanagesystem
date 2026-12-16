"""两个内置账号的个人阅读样例。以角色和账号主键绑定，随初始化事务一次性追加。"""
from collections import Counter
from datetime import date, datetime, time, timedelta
from hashlib import sha256
from random import Random
import re

from libraryms import db
from libraryms.account_security import account_key
from libraryms.collection_date import CollectionDate
from libraryms.loan_ledger import LoanRecord
from libraryms.loan_policy import ZONE, clock, due_date
from libraryms.models import (adminusr, normalusr, bookitem, bookCollect, bookBorrow,
                              bookBorrowHistory, bookDefaultRecord)
from libraryms.recommendation_events import DEMO_PREFIX, ReaderEvent
from scripts.book_import.preview import key


# 按偏好轮换。早期与近期分别选书，可在只加载基础馆藏时退回其他分类。
PREFERENCES = {
    "zjc": (("推理", "科幻", "推理", "经济", "编程", "科幻", "武侠", "历史", "推理", "计算机"),
            ("计算机", "编程", "推理", "计算机", "科幻", "编程", "经济", "科普")),
    "zzc": (("文学", "历史", "传记", "文学", "管理", "历史", "文学", "社会文化", "传记"),
            ("管理", "历史", "文学", "管理", "传记", "个人成长", "历史")),
}


def publication(book):
    # 出版日期只精确到月或年时，保守地取该月或该年的最后一天。
    from calendar import monthrange
    parts = re.match(r"^(\d{4})(?:[-年./](\d{1,2}))?(?:[-月./](\d{1,2}))?", book.pubdate or "")
    if not parts:
        return date.max
    year, month, day = parts.groups()
    try:
        y, m = int(year), int(month or 12)
        return date(y, m, int(day or monthrange(y, m)[1]))
    except ValueError:
        return date.max


def _millis(when):
    return int(when.timestamp()*1000)


def _closed_loan(owner, book, start, end, marker):
    role, uid = account_key(owner)
    due = due_date(start)
    base = dict(borrowusr=owner.username, name=book.name, borrowdate=start.date().isoformat())
    history = bookBorrowHistory(**base, returndate=end.date().isoformat())
    bill = bookDefaultRecord(**base, shouldreturndate=due.isoformat(), number=1, ispayfine=0, isreturnbook=1,
                             borrowtimestamp=str(_millis(start)), returntimestamp=str(_millis(end)))
    db.session.add_all([history, bill])
    db.session.flush()
    db.session.add(LoanRecord(request_key=marker, reader_role=role, reader_id=uid, reader_name=owner.username,
                              title=book.name, book_id=book.bid, borrowed_on=start.date(), due_on=due,
                              returned_on=end.date(), history_id=history.id, bill_id=bill.id))


def _plan(owner, catalog, today):
    name = owner.username
    role, uid = account_key(owner)
    prefix = f"{DEMO_PREFIX}{role}:{uid}:"
    # 借阅流水保留在历史中。任一已完成批次的标识都可防止重跑恢复后来取消的收藏。
    if LoanRecord.query.filter(LoanRecord.request_key.startswith(prefix)).first():
        return None
    existing = {key(title) for title, in db.session.query(bookBorrowHistory.name).filter_by(borrowusr=name)}
    saved = {code for code, in db.session.query(bookCollect.isbn).filter_by(username=name)}
    if role == "reader":
        # 不在同一本书的真实事件之间插入模拟行为。
        saved.update(code for code, in db.session.query(ReaderEvent.isbn).filter_by(reader_id=uid) if code)
    cutoff = today
    for active in bookBorrow.query.filter_by(borrowusr=name):
        existing.add(key(active.name))
        cutoff = min(cutoff, date.fromisoformat(active.borrowdate))
    for book, _ in catalog:
        if book.isbn in saved:
            existing.add(key(book.name))
    rng = Random("activity-v1/" + name)
    pool = list(catalog)
    rng.shuffle(pool)
    early, recent = PREFERENCES[name]
    result = []
    # 每次借一本，间隔至少 16 天，7–14 天内归还，早于已有未结借阅。
    count = 20 if role == "reader" else 18
    sessions = [("borrow", cutoff-timedelta(days=17*(count-i)), early[i % len(early)]) for i in range(count)]
    count = 16 if role == "reader" else 14
    sessions.extend(("collect", today-timedelta(days=10*(count-i)-6), recent[i % len(recent)])
                    for i in range(count))
    if role == "reader":
        sessions.extend(("view", today-timedelta(days=1+6*i), recent[(i+2) % len(recent)]) for i in range(24))

    for action, day, category in sorted(sessions, key=lambda row: row[1]):
        choices = [book for book, published in pool if published <= day and key(book.name) not in existing]
        if not choices:
            continue
        book = next((b for b in choices if b.type == category), None)
        if book is None:
            book = next((b for b in choices if b.type in early+recent), choices[0])
        existing.add(key(book.name))
        when = datetime.combine(day, time(rng.choice((10, 14, 18, 19, 20)), rng.randrange(5, 50)), ZONE)
        end = when+timedelta(days=rng.randint(7, 14), minutes=12) if action == "borrow" else None
        related = [b.isbn for b, published in pool if published <= day and b != book and b.type == book.type]
        results = rng.sample(related, min(5, len(related)))
        results.insert(rng.randrange(len(results)+1), book.isbn)
        result.append((action, book, when, end, results))
    if not any(row[0] == "borrow" for row in result):
        raise ValueError(f"{name} 没有可用于生成历史借阅的唯一馆藏，请检查书目及出版日期")
    return prefix, result


def _apply(owner, plan, dry_run):
    if plan is None:
        return None
    prefix, sessions = plan
    totals = Counter()
    for i, (action, book, when, end, results) in enumerate(sessions):
        marker = prefix + str(i)
        if action == "borrow":
            totals["已还借阅"] += 1
            if not dry_run:
                _closed_loan(owner, book, when, end, marker)
        if action == "collect":
            totals["收藏"] += 1
            if not dry_run:
                saved = bookCollect(username=owner.username, isbn=book.isbn)
                saved.date_record = CollectionDate(saved_on=when.date())
                db.session.add(saved)

        # 现有推荐表仅引用 normalusr.nid，管理员绝不能用 aid 写入。
        if not isinstance(owner, normalusr):
            continue
        source = ("keyword", "catalog", "semantic", "hybrid", "catalog")[i % 5]
        start = when-timedelta(minutes=4)
        events = []
        if source != "catalog":
            events.append(("search", source, start, None))
        events += [("impression", source, start+timedelta(seconds=3), None),
                   ("view", source, start+timedelta(seconds=32), book.isbn)]
        if action != "view":
            events.append((action, "library", when, book.isbn))
        if end:
            events.append(("return_approved", "library", end, book.isbn))
        totals["推荐事件"] += len(events)
        if not dry_run:
            for kind, origin, at, isbn in events:
                db.session.add(ReaderEvent(reader_id=owner.nid, event_key=marker+":"+kind,
                                           action=kind, source=origin, timestamp_ms=_millis(at), isbn=isbn,
                                           session_id=sha256(marker.encode()).hexdigest()[:32] if origin != "library" else None,
                                           results=results if kind == "impression" else None))
    return dict(totals)


def add_activity(*, dry_run=False):
    """固定目标，不创建账号，不处理在借、罚款、库存、审核或管理员操作日志。由调用者提交。"""
    owners = []
    for model, other, name in ((normalusr, adminusr, "zjc"), (adminusr, normalusr, "zzc")):
        query = model.query.filter_by(username=name)
        rows = (query if dry_run else query.with_for_update()).all()
        if len(rows) != 1 or rows[0].username != name or other.query.filter_by(username=name).first():
            raise ValueError(f"{name} 账号缺失、重名或角色不符")
        owners.append(rows[0])
    books = bookitem.query.order_by(bookitem.isbn, bookitem.bid).all()
    counts = Counter(b.isbn for b in books)
    catalog = [(b, publication(b)) for b in books if b.isbn and b.name and counts[b.isbn] == 1]
    today = clock().date()
    return {owner.username: _apply(owner, _plan(owner, catalog, today), dry_run) for owner in owners}

"""按馆藏版本核算实有册数。借还流水与人工调整分开记录。"""
from collections import Counter

from flask import g, request

from libraryms import app, db, management
from libraryms.catalog_actions import CatalogError, current
from libraryms.loan_ledger import linked, catalog_for
from libraryms.models import bookBorrow, bookitem
from libraryms.operations import api, audit, now, paginate, serial, StockPolicy, StockAdjustment


def threshold():
    policy = db.session.get(StockPolicy, 1)
    return policy.threshold if policy else 4


def snapshot(sample):
    borrowed, pending = Counter(), Counter()
    if sample:
        try:
            data = management.dataset()
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise CatalogError("模拟批次无法读取", 503) from exc
        for row in data["loans"]:
            if row["status"] in ("open", "pending"):
                target = pending if row["status"] == "pending" else borrowed
                target[row["isbn"]] += row["copies"]
        books = [dict(book_id=b["isbn"], **{k: b.get(k) for k in ("name", "isbn", "author", "number", "type")})
                 for b in data["catalog"]]
    else:
        pairs = linked(bookBorrow).all()
        for (row, _), book in zip(pairs, catalog_for(pairs)):
            bid = book.bid if book else None
            borrowed[bid] += max(0, row.borrownum or 0)
            pending[bid] += max(0, row.returnnum or 0)
        books = [dict(b._mapping) for b in db.session.query(
            bookitem.bid.label("book_id"), bookitem.name, bookitem.isbn, bookitem.author, bookitem.type,
            bookitem.number)]
    limit = 4 if sample else threshold()
    stats = Counter(available=0, borrowed=0, pending=0, total=0, empty=0, low=0, normal=0)
    for book in books:
        bid, n = book["book_id"], book["number"] or 0
        level = "empty" if n == 0 else "low" if n < limit else "normal"
        book.update(number=n, borrowed=borrowed[bid], pending=pending[bid],
                    total=n+borrowed[bid]+pending[bid], level=level)
        stats.update(available=n, borrowed=book["borrowed"], pending=book["pending"], total=book["total"])
        stats[level] += 1
    return books, dict(stats, threshold=limit, unmatched=borrowed[None]+pending[None])


@app.get("/api/admin/stock")
@api
def admin_stock():
    books, stats = snapshot(request.args.get("source") == "sample")
    q = request.args.get("q", "").strip().casefold()
    level = request.args.get("level", "")
    if level not in ("", "low", "empty", "normal", "scarce"):
        raise CatalogError("库存筛选项无效")
    rows = [b for b in books if (not level or level == b["level"] or level == "scarce" and b["level"] != "normal")
            and any(q in (b[k] or "").casefold() for k in ("name", "isbn", "type", "author"))]
    rows.sort(key=lambda b: (b["number"], -b["borrowed"], b["book_id"]))
    return dict(paginate(rows), stats=stats)


@app.post("/api/admin/stock-policy")
@api
def stock_policy(data):
    value = data.get("threshold")
    if type(value) is not int or not 2 <= value <= 999:
        raise CatalogError("预警线须为 2 至 999 之间的整数")
    policy = db.session.get(StockPolicy, 1, with_for_update=True)
    previous = policy.threshold if policy else 4
    if previous != data.get("expected"):
        raise CatalogError("预警线已变动，请刷新", 409)
    if not policy:
        policy = StockPolicy(id=1)
        db.session.add(policy)
    policy.threshold = value
    audit("stock_policy", previous=previous, threshold=value)
    db.session.commit()
    return dict(msg="预警线已更新")


def adjustment_record(book, value, reason, note):
    db.session.add(StockAdjustment(created_at=now(), operator=g.account.username, book_id=book.bid,
                                   name=book.name, isbn=book.isbn, previous=book.number or 0,
                                   current=value, reason=reason, note=note))


@app.post("/api/admin/stock-adjust")
@api
def stock_adjust(data):
    delta, reason, note = data.get("delta"), data.get("reason"), data.get("note", "")
    if type(delta) is not int or not delta or type(data.get("expected")) is not int:
        raise CatalogError("请输入非零整数调整量及原库存")
    if reason not in ("采购入库", "报损", "遗失", "盘点纠正") or not isinstance(note, str) or len(note) > 240:
        raise CatalogError("请选择调整原因，备注最多 240 字")
    if (reason == "采购入库" and delta < 0) or (reason in ("报损", "遗失") and delta > 0):
        raise CatalogError("调整方向与原因不符")
    book = current(data)
    previous = book.number or 0
    value = previous + delta
    if previous != data["expected"]:
        raise CatalogError("可借库存已变化，请刷新后再调整", 409)
    if not 0 <= value <= 999999999:
        raise CatalogError("调整后可借库存须在 0 至 999999999 之间")
    adjustment_record(book, value, reason, note.strip())
    audit("stock_adjust", book_id=book.bid, isbn=book.isbn, name=book.name,
          previous=previous, current=value, reason=reason)
    book.number = value
    db.session.commit()
    return dict(msg="库存已调整", number=value)


@app.get("/api/admin/stock-changes")
@api
def stock_changes():
    term = request.args.get("q", "").strip()
    query = StockAdjustment.query.order_by(StockAdjustment.id.desc())
    if term:
        query = query.filter(db.or_(*(field.contains(term, autoescape=True) for field in
                                     (StockAdjustment.name, StockAdjustment.isbn, StockAdjustment.operator))))
    result = paginate(query, query.count())
    result["items"] = [serial(row) for row in result["items"]]
    return result

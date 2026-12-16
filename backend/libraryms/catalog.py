"""管理端馆藏查询。正式馆藏直接在数据库中筛选、排序和分页。"""

from hashlib import sha256
import json

from flask import jsonify, request

from libraryms import app, db, management
from libraryms.loan_service import book_details
from libraryms.models import bookitem, booknewitem

PAGE_SIZE = 10
SORT_FIELDS = {"new": "book_id", "title": "name", "few": "number", "many": "number"}


def revision(book):
    return sha256(json.dumps(book_details(book), sort_keys=True).encode()).hexdigest()


def compact(book):
    data = book_details(book)
    data.pop("intro")
    return dict(data, book_id=book.bid, version=revision(book))


def live_page(term, category, stock, sort, page, export=False):
    from libraryms.inventory import threshold
    limit = threshold()
    n = bookitem.number
    filters = {"empty": n == 0, "low": n.between(1, limit-1), "normal": n >= limit, "scarce": n < limit}
    total, available, empty, low = db.session.query(
        db.func.count(bookitem.bid), db.func.sum(n),
        db.func.count(db.case((filters["empty"], 1))),
        db.func.count(db.case((filters["low"], 1))),
    ).one()
    stats = dict(books=total, available=int(available or 0), empty=empty, low=low,
                 pending=booknewitem.query.count(), threshold=limit)
    categories = [name for name, in db.session.query(bookitem.type).distinct().order_by(bookitem.type) if name]
    query = bookitem.query
    if term:
        query = query.filter(db.or_(*(column.contains(term, autoescape=True)
                                      for column in (bookitem.name, bookitem.author, bookitem.isbn, bookitem.publish))))
    if category:
        query = query.filter(bookitem.type == category)
    if stock:
        query = query.filter(filters[stock])
    field = {"new": bookitem.bid.desc(), "title": bookitem.name, "few": n, "many": n.desc()}[sort]
    if export:
        if "ids" in request.args:
            ids = request.args["ids"].split(",")
            if not all(v.isascii() and v.isdigit() and len(v) <= 10 for v in ids):
                raise ValueError
            query = query.filter(bookitem.bid.in_(list(map(int, ids))))
        return [{k: v for k, v in book_details(b).items() if k != "key"}
                for b in query.order_by(field, bookitem.bid.desc())]
    total = query.count()
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, pages)
    rows = query.order_by(field, bookitem.bid.desc()).offset((page-1)*PAGE_SIZE).limit(PAGE_SIZE)
    return dict(stats=stats, categories=categories, items=[compact(b) for b in rows],
                total=total, pages=pages, page=page)


def sample_page(books, term, category, stock, sort, page):
    stats = dict(books=len(books), available=sum(b["number"] for b in books),
                 empty=sum(b["number"] == 0 for b in books), low=sum(1 <= b["number"] <= 3 for b in books))
    categories = sorted({b["type"] for b in books if b.get("type")})
    rows = []
    for b in books:
        level = "empty" if not b["number"] else "low" if b["number"] < 4 else "normal"
        if (stock and level != stock and not (stock == "scarce" and level != "normal")) or (category and b.get("type") != category):
            continue
        if term and not any(term.casefold() in (b.get(k) or "").casefold() for k in ("name", "author", "isbn", "publish")):
            continue
        rows.append(b)
    key = "available_on" if sort == "new" else SORT_FIELDS[sort]
    rows.sort(key=lambda b: (b.get(key), b["isbn"]), reverse=sort in ("new", "many"))
    pages = max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, pages)
    return dict(stats=stats, categories=categories, items=rows[(page-1)*PAGE_SIZE:page*PAGE_SIZE],
                total=len(rows), pages=pages, page=page)


@app.get("/api/admin/books")
@app.get("/api/admin/book")
def admin_catalog():
    args = request.args
    source = args.get("source", "live")
    if source not in ("live", "sample"):
        return jsonify(msg="数据源不存在"), 400
    sample = source == "sample"
    if sample:
        try:
            data = management.dataset()
        except (OSError, ValueError, KeyError, TypeError):
            return jsonify(msg="模拟批次缺失或校验失败，请重新生成第二阶段数据。"), 503
    if request.path.endswith("/books"):
        sort, stock = args.get("sort", "new"), args.get("stock", "")
        if sort not in SORT_FIELDS or stock not in ("", "normal", "low", "empty", "scarce"):
            return jsonify(msg="筛选项无效"), 400
        filters = (args.get("q", "").strip(), args.get("category", ""), stock, sort,
                   max(1, args.get("page", 1, type=int)))
        if "export" in args:
            if sample:
                return jsonify(msg="模拟馆藏仅供查看"), 403
            try:
                items = live_page(*filters, export=True)
                from libraryms.operations import audit
                scope = "已勾选" if "ids" in args else "筛选结果" if any(filters[:3]) else "全部馆藏"
                audit("book_export", count=len(items), scope=scope)
                db.session.commit()
                return jsonify(items=items)
            except ValueError:
                return jsonify(msg="请核对选中的馆藏编号"), 400
        return jsonify(sample_page(data["catalog"], *filters) if sample else live_page(*filters))

    if sample:
        key = args.get("isbn")
        result = next((b for b in data["catalog"] if b["isbn"] == key), None)
    else:
        key = args.get("book_id", type=int)
        book = db.session.get(bookitem, key) if key else None
        result = dict(compact(book), intro=book.intro) if book else None
    if not result:
        return jsonify(msg="未找到该版本图书，请刷新馆藏"), 404
    if not sample:
        data = management.live_data()
    loans = [row for row in data["loans"] if management.book_key(row) == key]
    return jsonify(**result, borrowed=len(loans),
                   active=sum(row["copies"] for row in loans if row["status"] in ("open", "pending")),
                   collected=sum(management.book_key(row) == key for row in data["saved"]))

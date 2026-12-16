"""管理中心只读查询。业务库按表批量读取，演示数据来自独立的第二阶段文件。"""
from collections import Counter, defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
import json

from flask import jsonify, request
from sqlalchemy import inspect

from libraryms import app, db
from libraryms.collection_date import CollectionDate
from libraryms.models import (SimulationBatch, adminusr, bookBorrow, bookBorrowHistory,
                              bookCollect, bookDefaultRecord, bookitem, normalusr, usrinfo)
from scripts.reader_simulation.__main__ import OUTPUT_ROOT, hashes, read

SAMPLE = OUTPUT_ROOT / "stage2"
ZONE = timezone(timedelta(hours=8))
EVENTS = {"search": "搜索", "view": "查看详情", "collect": "收藏", "uncollect": "取消收藏",
          "borrow": "借出", "borrow_rejected": "借阅未成功", "return_request": "申请归还",
          "return_approved": "归还通过"}
REASONS = {"limit": "达到借阅上限", "out_of_stock": "库存不足", "overdue": "有逾期未还图书"}


def day(value):
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return ""


def reader(username, **info):
    return dict(username=username, loans=[], saved=[], recent=[], **info)


def title(book):
    return {key: book[key] for key in ("name", "isbn", "author", "type", "book_id") if key in book}


def book_key(row):
    # 未关联的日常流水不能按书名或 ISBN 猜测版本。模拟快照无数据库主键。
    return row.get("book_id") if "book_id" in row else row.get("isbn")


@lru_cache(maxsize=1)
def sample_data(folder, version):
    # 生成批次时已经执行过逐条回放。只读报表核对文件摘要后直接使用期末数据。
    manifest = read(folder / "manifest.json")
    if (manifest.get("synthetic") is not True or manifest.get("stage") != 2
            or hashes(folder) != manifest["sha256"]):
        raise ValueError("文件与第二阶段清单不符")
    books = {b["isbn"]: b for b in read(folder / "catalog.json")}
    users = {u["user_id"]: u for u in read(folder / "users.json")}
    state = read(folder / "state.json")
    people = {uid: reader(uid, group=u["group"], activity=u["activity"], registered=u["registered_on"])
              for uid, u in users.items()}
    for loan in reversed(read(folder / "loans.json")):
        people[loan["user_id"]]["loans"].append(dict(
            **title(books[loan["isbn"]]), start=loan["borrowed_at"][:10],
            due=loan["due"], end=(loan["returned_at"] or "")[:10], status=loan["status"],
            overdue=loan["overdue"], copies=1))
    latest = defaultdict(lambda: deque(maxlen=50))
    dates = {}
    with (folder / "events.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            e = json.loads(line)
            action, uid = e["action"], e["user_id"]
            if action not in EVENTS:
                continue
            if action == "collect":
                dates[uid, e["isbn"]] = e["time"][:10]
            label = e["query"] if action == "search" else books[e["isbn"]]["name"]
            latest[uid].appendleft(dict(time=e["time"][:16].replace("T", " "), name=label,
                                        action=EVENTS[action], reason=REASONS.get(e.get("reason"))))
    for c in state["collections"]:
        uid, code = c["user_id"], c["isbn"]
        people[uid]["saved"].append(dict(**title(books[code]), date=dates[uid, code]))
    for uid, user in people.items():
        user["recent"] = list(latest[uid])
        user["saved"].sort(key=lambda s: s["date"], reverse=True)
    result = summarize(people, state["available"], read(folder / "summary.json")["end"])
    result["catalog"] = [dict(b, number=state["available"][code]) for code, b in books.items()]
    result["overview"]["groups"] = Counter(u["group"] for u in people.values())
    return result


def has_import():
    return inspect(db.engine).has_table("sim_batch") and SimulationBatch.query.first() is not None


def simulated_name(name):
    return name.startswith("sim_") and len(name) == 8 and name[4:].isdigit() and 1 <= int(name[4:]) <= 500


def live_data():
    now = datetime.now(ZONE)
    imported = has_import()
    profiles = {p.username: p for p in usrinfo.query.all()}
    admins = {name for name, in db.session.query(adminusr.username)}
    people = {}
    for name, in db.session.query(normalusr.username).order_by(normalusr.nid):
        if not name or name in admins or (imported and simulated_name(name)):
            continue
        p = profiles.get(name)
        people[name] = reader(name, sex=p.sex if p else "", tel=p.tel if p else "", intro=p.intro if p else "")
    books = [dict(b._mapping) for b in db.session.query(
        bookitem.bid.label("book_id"), bookitem.isbn, bookitem.name, bookitem.author, bookitem.type, bookitem.number)]
    codes = Counter(b["isbn"] for b in books)
    by_isbn = {b["isbn"]: b for b in books if b["isbn"] and codes[b["isbn"]] == 1}
    from libraryms.loan_reports import activity
    for row, item, entry, book, days in activity():
        name = row.borrowusr
        if name not in people:
            continue
        info = dict(name=book.name if book else row.name, book_id=book.bid if book else None,
                    isbn=book.isbn if book else None,
                    author=book.author if book else "", type=book.type if book else "")
        start = day(row.borrowdate)
        end = "" if item else day(row.returndate)
        due = day(item.shouldreturndate) if item else day(entry.due_on) if entry else ""
        late = days > 0 if days is not None else bool(item and due and due < now.date().isoformat())
        status = ("pending" if item.ischecking == 1 else "open") if item else ("returned" if end else "unknown")
        count = (item.borrownum or 0) + (item.returnnum or 0) if item else 1
        user = people[name]
        user["loans"].append(dict(**info, start=start, due=due, end=end, status=status,
                                  overdue=late, copies=count, loan_id=entry.loan_id if entry else None))
        for when, action in ((start, "借出"), (end, "已归还")):
            if when:
                user["recent"].append(dict(time=when, action=action, name=row.name))
    saved_dates = {d.collection_id: d.saved_on.isoformat() for d in CollectionDate.query.all()}
    for c in bookCollect.query.order_by(bookCollect.id.desc()):
        if c.username not in people:
            continue
        book = by_isbn.get(c.isbn)
        info = title(book) if book else dict(book_id=None, name="书目已移除或无法关联", isbn=c.isbn, author="", type="")
        user = people[c.username]
        user["saved"].append(dict(**info, date=saved_dates.get(c.id, "")))
        if c.id in saved_dates:
            user["recent"].append(dict(time=saved_dates[c.id], action="收藏", name=info["name"]))
    for user in people.values():
        user["loans"].sort(key=lambda r: r["start"], reverse=True)
        user["recent"] = sorted(user["recent"], key=lambda r: r["time"], reverse=True)[:50]
    return summarize(people, {i: b["number"] or 0 for i, b in enumerate(books)}, now.date().isoformat())


def summarize(people, stock, today):
    loans, saved, counts = [], [], Counter()
    for uid, u in people.items():
        history = u["loans"]
        tags = Counter(b["type"] for b in history + u["saved"] if b["type"])
        active = [b for b in history if b["status"] in ("open", "pending")]
        latest = max((b["start"] for b in history), default="")
        u.update(tags=tags.most_common(3), latest=latest, borrowed=len(history), collected=len(u["saved"]),
                 active=sum(b["copies"] for b in active), pending=sum(b["status"] == "pending" for b in active),
                 overdue=sum(b["overdue"] for b in active))
        counts["pending"] += u["pending"]
        counts["overdue"] += u["overdue"]
        counts["active"] += u["active"]
        if latest:
            age = (date.fromisoformat(today) - date.fromisoformat(latest)).days
            counts["month" if age < 30 else "quarter" if age < 90 else "older"] += 1
        else:
            counts["never"] += 1
        loans.extend(dict(**b, username=uid) for b in history)
        saved.extend(dict(**b, username=uid) for b in u["saved"])
    loans.sort(key=lambda b: b["start"], reverse=True)
    saved.sort(key=lambda b: b["date"], reverse=True)
    trend = defaultdict(lambda: dict(borrow=0, returned=0))
    for loan in loans:
        for field, label in (("start", "borrow"), ("end", "returned")):
            if loan[field]:
                trend[loan[field][:7]][label] += 1

    def top(rows):
        titles = {book_key(b): title(b) for b in rows if book_key(b)}
        totals = Counter(book_key(b) for b in rows if book_key(b))
        return [dict(**titles[key], count=totals[key])
                for key in sorted(totals, key=lambda k: (-totals[k], k))[:10]]

    overview = dict(asOf=today, readers=len(people), books=len(stock), available=sum(stock.values()),
                    borrowed=len(loans), collected=len(saved), trend=dict(trend), counts=counts,
                    hotLoans=top(loans), hotSaved=top(saved),
                    gender=Counter(p.get("sex") or "未填写" for p in people.values()))
    return dict(overview=overview, people=people, loans=loans, saved=saved)


def dataset():
    source = request.args.get("source", "live")
    if source == "live":
        return live_data()
    if source != "sample":
        raise ValueError("数据源不存在")
    manifest = SAMPLE / "manifest.json"
    return sample_data(SAMPLE, manifest.stat().st_mtime_ns)


@app.get("/api/admin/overview")
@app.get("/api/admin/readers")
@app.get("/api/admin/reader")
def admin_data():
    try:
        data = dataset()
    except (OSError, ValueError, KeyError, TypeError):
        if request.args.get("source") == "sample":
            return jsonify(msg="模拟批次缺失或校验失败，请重新生成第二阶段数据。"), 503
        if request.args.get("source", "live") != "live":
            return jsonify(msg="数据源不存在"), 400
        raise
    route = request.path.rsplit("/", 1)[1]
    if route == "overview":
        return jsonify(data["overview"])
    if route == "reader":
        person = data["people"].get(request.args.get("username"))
        if person is None:
            return jsonify(msg="读者不存在"), 404
        return jsonify(person)

    tab = request.args.get("tab", "people")
    term = request.args.get("q", "").strip().casefold()
    status = request.args.get("status", "")
    if tab not in ("people", "loans", "saved") or status not in ("", "pending", "active", "overdue", "never"):
        return jsonify(msg="无效的查询条件"), 400
    if tab == "people":
        rows = [dict((k, v) for k, v in u.items() if k not in ("loans", "saved", "recent", "tel", "intro"))
                for u in data["people"].values()
                if not status or (not u["borrowed"] if status == "never" else u[status])]
        rows.sort(key=lambda r: (r["latest"], r["borrowed"]), reverse=True)
    else:
        rows = data[tab]
        if "book_id" in request.args or "isbn" in request.args:
            sample = request.args.get("source") == "sample"
            key = request.args.get("isbn") if sample else request.args.get("book_id", type=int)
            if not key or ("book_id" if sample else "isbn") in request.args:
                return jsonify(msg="无效的馆藏编号"), 400
            rows = [r for r in rows if book_key(r) == key]
    if term:
        rows = [r for r in rows if term in r["username"].casefold() or term in (r.get("name") or "").casefold()]
    pages = max(1, (len(rows) + 9) // 10)
    page = min(pages, max(1, request.args.get("page", 1, type=int)))
    return jsonify(items=rows[10 * (page-1):10 * page], total=len(rows), pages=pages, page=page)

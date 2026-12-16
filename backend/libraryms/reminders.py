"""逾期工作台和读者站内信。消息与催还记录原子提交。"""
from datetime import date

from flask import g, request

from libraryms import app, db, management
from libraryms.catalog_actions import CatalogError
from libraryms.loan_ledger import LoanRecord, linked, catalog_for
from libraryms.loan_migration import parse_day
from libraryms.loan_policy import clock, overdue_days
from libraryms.models import adminusr, normalusr, bookBorrow, bookDefaultRecord
from libraryms.operations import Reminder, Notification, api, audit, now, paginate, serial


def category(days):
    if days <= 0:
        return "soon"
    return "week" if days <= 7 else "month" if days <= 30 else "long"


def active(at, selected=None):
    query = linked(bookBorrow).order_by(bookBorrow.id)
    if selected is not None:
        query = query.filter(LoanRecord.loan_id.in_(selected)).with_for_update()
    pairs = query.all()
    ids = [loan.loan_id for _, loan in pairs if loan]
    history = {key: (count, sent) for key, count, sent in db.session.query(
        Reminder.loan_id, db.func.count(Reminder.id), db.func.max(Reminder.sent_on)
    ).filter(Reminder.loan_id.in_(ids)).group_by(Reminder.loan_id)}
    bills = {b.id: b for b in bookDefaultRecord.query.filter(
        bookDefaultRecord.id.in_([loan.bill_id for _, loan in pairs if loan]))}
    users = set()
    for role, model, field in (("reader", normalusr, normalusr.nid), ("admin", adminusr, adminusr.aid)):
        owners = [loan.reader_id for _, loan in pairs if loan and loan.reader_role == role]
        users.update((role, uid, name) for uid, name in db.session.query(field, model.username).filter(field.in_(owners)))
    imported = management.has_import()
    for (row, loan), book in zip(pairs, catalog_for(pairs)):
        if imported and management.simulated_name(row.borrowusr or ""):
            continue
        if row.ischecking == 1 or row.returnnum or not row.borrownum or row.borrownum < 0:
            continue
        due = parse_day(row.shouldreturndate)
        if not due:
            continue
        bill = bills.get(loan.bill_id) if loan else None
        late = overdue_days(loan, bill, at) if loan and loan.due_on else None
        distance = (at.date() - due).days
        days = (late or min(0, distance)) if late is not None else distance
        if days < -3:
            continue
        count, last = history.get(loan.loan_id if loan else None, (0, None))
        blocked = ""
        if (not loan or loan.issue or loan.returned_on or loan.due_on != due or not book or not bill
                or bill.isreturnbook or late is None or row.borrowusr != loan.reader_name
                or (loan.reader_role, loan.reader_id, loan.reader_name) not in users):
            blocked = "记录待核对"
        elif last == at.date():
            blocked = "今日已提醒"
        elif days <= 0:
            blocked = "尚未逾期"
        yield dict(id=row.id, loan_id=loan.loan_id if loan else None, version=loan.version if loan else None,
                   username=row.borrowusr, name=book.name if book else row.name, isbn=book.isbn if book else None,
                   start=row.borrowdate, due=due.isoformat(), days=days, copies=row.borrownum, group=category(days),
                   count=count, last=last.isoformat() if last else None, blocked=blocked), loan


def sample_rows(data):
    today = date.fromisoformat(data["overview"]["asOf"])
    for i, row in enumerate(data["loans"]):
        if row["status"] == "open":
            days = (today - date.fromisoformat(row["due"])).days
            if days >= -3:
                yield dict(row, id=i, days=days, group=category(days), count=0, blocked="只读")


@app.get("/api/admin/overdue")
@api
def admin_overdue():
    at = clock()
    sample = request.args.get("source") == "sample"
    if sample:
        try:
            data = management.dataset()
            rows = list(sample_rows(data))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise CatalogError("模拟批次无法读取", 503) from exc
    else:
        rows = [row for row, _ in active(at)]
    stats = {group: sum(r["group"] == group for r in rows) for group in ("soon", "week", "month", "long")}
    stats.update(asOf=data["overview"]["asOf"] if sample else at.date().isoformat(),
                 overdue=len(rows)-stats["soon"])
    group = request.args.get("group", "overdue")
    if group not in ("soon", "week", "month", "long", "overdue"):
        raise CatalogError("无效的时长分组")
    term = request.args.get("q", "").strip().casefold()
    rows = [r for r in rows if (r["group"] == group or group == "overdue" and r["days"] > 0)
            and any(term in (r.get(k) or "").casefold() for k in ("username", "name", "isbn", "loan_id"))]
    rows.sort(key=lambda r: (r["days"], r["id"]), reverse=request.args.get("sort") != "asc")
    if "export" in request.args:
        if sample:
            raise CatalogError("模拟数据仅供查看", 403)
        audit("overdue_export", count=len(rows))
        db.session.commit()
        return dict(items=rows, stats=stats)
    return dict(paginate(rows), stats=stats)


@app.post("/api/admin/remind")
@api
def send_reminders(data):
    batch = data.get("loans")
    if not isinstance(batch, list) or not 1 <= len(batch) <= 100:
        raise CatalogError("每次请选择 1 至 100 条借阅")
    versions = {}
    for entry in batch:
        if (not isinstance(entry, dict) or not isinstance(entry.get("loan_id"), str)
                or type(entry.get("version")) is not int or entry["loan_id"] in versions):
            raise CatalogError("请选择有效且不重复的借阅流水")
        versions[entry["loan_id"]] = entry["version"]
    at = clock()
    targets = list(active(at, list(versions)))
    if len(targets) != len(batch) or any(r["blocked"] or versions[loan.loan_id] != loan.version for r, loan in targets):
        raise CatalogError("存在已提醒、已归还、待审或状态变化的记录，整批未发送，请刷新", 409)
    for row, loan in targets:
        reminder = Reminder(loan_id=loan.loan_id, sent_on=at.date(), created_at=at.replace(tzinfo=None),
                            operator=g.account.username, username=loan.reader_name, name=row["name"],
                            isbn=row["isbn"], days=row["days"], due=loan.due_on)
        db.session.add(reminder)
        db.session.flush()
        db.session.add(Notification(reader_id=loan.reader_id, reader_role=loan.reader_role, reminder_id=reminder.id))
    audit("remind", count=len(targets))
    db.session.commit()
    return dict(msg=f"已发送 {len(targets)} 条站内提醒")


def messages():
    return db.session.query(Reminder, Notification).join(Notification, Notification.reminder_id == Reminder.id)


@app.get("/api/admin/reminders")
@api
def reminder_history():
    query = messages().order_by(Reminder.id.desc())
    term = request.args.get("q", "").strip()
    if term:
        query = query.filter(db.or_(*(col.contains(term, autoescape=True) for col in
                                     (Reminder.username, Reminder.name, Reminder.isbn, Reminder.loan_id))))
    result = paginate(query, query.count())
    result["items"] = [dict(serial(r), read=bool(n.read_at)) for r, n in result["items"]]
    return result


def mine():
    return messages().filter(Notification.reader_id == g.security.account_id,
                             Notification.reader_role == g.security.role, Reminder.username == g.account.username)


@app.get("/api/notifications")
@api
def my_notifications():
    query = mine()
    unread = query.filter(Notification.read_at.is_(None)).count()
    if request.args.get("count") == "1":
        return dict(unread=unread)
    result = paginate(query.order_by(Notification.id.desc()), query.count())
    result["items"] = [dict(id=n.id, name=r.name, isbn=r.isbn, due=r.due.isoformat(), days=r.days,
                            created_at=r.created_at.isoformat(), read=bool(n.read_at)) for r, n in result["items"]]
    return dict(result, unread=unread)


@app.post("/api/notifications/read")
@api
def read_notifications(data):
    query = mine().filter(Notification.read_at.is_(None))
    if data.get("all") is not True:
        if type(data.get("id")) is not int:
            raise CatalogError("请选择站内通知")
        query = query.filter(Notification.id == data["id"])
    stamp = now()
    for _, notification in query.with_for_update():
        notification.read_at = stamp
    db.session.commit()
    return dict(msg="已标为已读")

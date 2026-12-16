"""集中处理借还事务。调用入口只从已验证的登录会话取账号。"""
from hashlib import sha256

from flask import g, jsonify, request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.exc import SQLAlchemyError

from libraryms import db
from libraryms import loan_policy as policy
from libraryms.recommendation_events import record_books, record_shortage
from libraryms.loan_ledger import (LoanError, LoanRecord, catalog_for, issue_one, linked,
                                   lock_reader, owned, resolve_book)
from libraryms.models import bookBorrow, bookBorrowHistory, bookDefaultRecord, bookitem


def transact(operation):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(msg="请求格式错误"), 400
    try:
        result = operation(data, policy.clock())
        db.session.commit()
        return jsonify(result)
    except LoanError as exc:
        db.session.rollback()
        if getattr(exc, "shortage", None):
            record_shortage(g.account, *exc.shortage)
        return jsonify(msg=str(exc), **exc.details), exc.status
    except IntegrityError:
        db.session.rollback()
        return jsonify(msg="记录已变化，请先核对借阅流水"), 409
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(msg="借阅状态未确认，请刷新后核对"), 503


def book_details(book):
    if not book:
        return None
    return dict(key=book.bid, name=book.name, isbn=book.isbn, author=book.author,
                type=book.type, publish=book.publish, pubdate=book.pubdate,
                intro=book.intro, price=book.price, number=book.number)


def serialize(row, loan, book, now, bill=None):
    item = dict(id=row.id, key=row.id, name=row.name, borrowusr=row.borrowusr,
                borrowdate=row.borrowdate, book=book_details(book), book_id=book.bid if book else None)
    if loan:
        item.update(loan_id=loan.loan_id, version=loan.version, issue=loan.issue,
                    policy="legacy" if loan.legacy_batch else "calendar30",
                    pending_on=loan.pending_on.isoformat() if loan.pending_on else None)
    if isinstance(row, bookBorrowHistory):
        item["returndate"] = row.returndate
        return item
    item["shouldreturndate"] = row.shouldreturndate
    if isinstance(row, bookBorrow):
        item.update(borrownum=row.borrownum, ischecking=row.ischecking, returnnum=row.returnnum)
    else:
        bill = row
        item.update(number=row.number, returntimestamp=row.returntimestamp, isreturnbook=row.isreturnbook)
    if bill:
        item.update(borrowtimestamp=bill.borrowtimestamp, ispayfine=bill.ispayfine)
    days = policy.overdue_days(loan, bill, now)
    item.update(overdue_days=days, overduedays=days, isoverdue=bool(days and days > 0))
    return item


def listings(model, admin=False):
    query = linked(model) if admin else owned(model, g.account)
    pairs = query.order_by(model.id.desc()).all()
    now = policy.clock()
    bills = {}
    if admin and model is bookBorrow:
        ids = [loan.bill_id for _, loan in pairs if loan and loan.bill_id]
        bills = {b.id: b for b in bookDefaultRecord.query.filter(bookDefaultRecord.id.in_(ids))}
    return [serialize(row, loan, book, now, bills.get(loan.bill_id) if loan else None)
            for (row, loan), book in zip(pairs, catalog_for(pairs))]


def checkout(data, now):
    if type(data.get("borrownum", 1)) is not int or data.get("borrownum", 1) != 1:
        raise LoanError("每笔只能借出一册", 400)
    reader = lock_reader(g.account)
    book = resolve_book(data)
    key = data.get("request_id") or request.headers.get("Idempotency-Key")
    if not key and not data.get("book_id") and type(data.get("timestamp")) is int:
        key = f"legacy:{book.bid}:{data['timestamp']}"
    if not isinstance(key, str) or not key.strip() or len(key) > 128:
        raise LoanError("请提供有效的借阅请求编号", 400)
    digest = sha256(f"{g.security.role}:{g.security.account_id}:{key}".encode()).hexdigest()
    previous = LoanRecord.query.filter_by(request_key=digest).with_for_update().first()
    if previous:
        if previous.book_id != book.bid or previous.reader_name != reader.username:
            raise LoanError("重复请求的书目或账号不同，请重新确认")
        db.session.refresh(book)
        return receipt(previous, book, now, replayed=True)
    policy.check_eligibility(reader, book, now)
    changed = bookitem.query.filter(bookitem.bid == book.bid, bookitem.number > 0).update(
        {bookitem.number: bookitem.number - 1}, synchronize_session=False)
    if not changed:
        error = LoanError("本书已借完", number=0, code="out_of_stock")
        error.shortage = (book.isbn, digest)
        raise error
    db.session.refresh(book)
    loan = issue_one(reader, book, now, policy.due_date(now), digest)
    record_books(reader, "borrow", [book.isbn], key="loan:" + loan.loan_id)
    return receipt(loan, book, now)


def receipt(loan, book, now, replayed=False):
    bill = db.session.get(bookDefaultRecord, loan.bill_id)
    if not bill:
        raise LoanError("该请求已处理，原账单已归档")
    return dict(msg="借阅成功", number=book.number, loan_id=loan.loan_id, replayed=replayed,
                loan=serialize(bill, loan, book, now))


def require_id(data):
    if type(data.get("id")) is not int or data["id"] < 1:
        raise LoanError("请指定借阅记录", 400)
    return data["id"]


def claim(loan, version):
    # 明确比较旧版本，拒绝驳回后重新提交时迟到的审核，也覆盖无行锁的数据库。
    if type(version) is not int or version != loan.version:
        raise LoanError("申请已变化，请刷新核对")
    changed = LoanRecord.query.filter_by(loan_id=loan.loan_id, version=version).update(
        {LoanRecord.version: version + 1}, synchronize_session="fetch")
    if not changed:
        raise LoanError("该操作已处理，请刷新核对")


def current(data, admin=False):
    query = linked(bookBorrow) if admin else owned(bookBorrow, g.account)
    pair = query.filter(bookBorrow.id == require_id(data)).with_for_update().first()
    if not pair:
        raise LoanError("借阅状态已变化，请刷新核对")
    row, loan = pair
    if (row.name != data.get("name") or (admin and row.borrowusr != data.get("borrowusr"))
            or (loan and loan.issue)):
        raise LoanError("借阅信息不匹配，请联系管理员核对")
    if loan and (data.get("loan_id") != loan.loan_id or data.get("version") != loan.version):
        raise LoanError("申请已变化，请刷新核对")
    if not loan and (admin or data.get("loan_id")):
        raise LoanError("请先核对旧记录并完成借阅迁移")
    if loan:
        claim(loan, data.get("version"))
    return row, loan


def apply_return(data, now):
    row, loan = current(data)
    count, pending = row.borrownum or 0, row.returnnum or 0
    if count < 1 or data.get("expectedCount") != count or data.get("expectedPending") != pending:
        raise LoanError("请核对可归还册数后重试")
    changed = bookBorrow.query.filter_by(id=row.id, borrownum=count, returnnum=row.returnnum).update(
        {bookBorrow.borrownum: count - 1, bookBorrow.returnnum: pending + 1,
         bookBorrow.ischecking: 1}, synchronize_session=False)
    if changed != 1:
        raise LoanError("申请已处理，请刷新核对")
    if loan:
        loan.pending_on = now.date()
    return dict(msg="归还申请已提交", borrownum=count - 1, returnnum=pending + 1, ischecking=1,
                version=loan.version if loan else None)


def review(data, now, approve):
    row, loan = current(data, admin=True)
    pending = row.returnnum or 0
    if row.ischecking != 1 or pending < 1 or pending != data.get("returnnum"):
        raise LoanError("待审核册数已变化")
    from libraryms.operations import audit
    audit("return_approve" if approve else "return_reject", book_id=loan.book_id, name=row.name,
          return_id=row.id, copies=pending, before={"status": "待审核", "pending": pending},
          after={"status": "已通过" if approve else "已驳回", "pending": 0})
    if not approve:
        row.borrownum += pending
        row.returnnum, row.ischecking = 0, -1
        loan.pending_on = None
        return dict(msg="归还申请已驳回")

    history = db.session.get(bookBorrowHistory, loan.history_id, with_for_update=True)
    bill = db.session.get(bookDefaultRecord, loan.bill_id, with_for_update=True)
    if not history or not bill or history.returndate or bill.isreturnbook or not loan.book_id:
        raise LoanError("历史记录或账单状态异常，请先核对")
    if row.borrownum:
        # 迁移前聚合的多册借阅，全部归还后才结清这笔旧历史。
        row.returnnum, row.ischecking = 0, 0
    else:
        history.returndate = now.date().isoformat()
        bill.isreturnbook = 1
        bill.returntimestamp = str(int(now.timestamp() * 1000))
        loan.returned_on = now.date()
        loan.active_id = None
        db.session.delete(row)
    db.session.flush()
    restored = bookitem.query.filter(bookitem.bid == loan.book_id, bookitem.number.isnot(None)).update(
        {bookitem.number: bookitem.number + pending}, synchronize_session=False)
    if restored != 1:
        raise LoanError("馆藏余量异常，归还未完成")
    return dict(msg="已确认归还", returned=pending)


def pay(data, now):
    pair = owned(bookDefaultRecord, g.account).filter(
        bookDefaultRecord.id == require_id(data)).with_for_update().first()
    if not pair:
        raise LoanError("未找到待处理账单")
    bill, loan = pair
    if bill.name != data.get("name") or (loan and (loan.issue or loan.loan_id != data.get("loan_id"))):
        raise LoanError("账单信息不匹配，请刷新核对")
    if not policy.overdue_days(loan, bill, now):
        raise LoanError("本笔无待缴费用")
    changed = bookDefaultRecord.query.filter_by(id=bill.id, ispayfine=0).update(
        {bookDefaultRecord.ispayfine: 1}, synchronize_session=False)
    if not changed:
        raise LoanError("账单已处理，请刷新核对")
    if loan:
        claim(loan, loan.version)
    return dict(msg="已模拟缴费", ispayfine=1)

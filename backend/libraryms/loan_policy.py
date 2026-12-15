"""借期按北京时间自然日计算。旧记录继续按原时间戳四舍五入计费。"""
from datetime import datetime, timedelta, timezone

from libraryms.loan_ledger import LoanError, catalog_for, owned
from libraryms.models import bookBorrow, bookDefaultRecord

ZONE = timezone(timedelta(hours=8))
LOAN_DAYS = 30
MAX_ACTIVE = 5
MAX_PER_BOOK = 2


def clock():
    return datetime.now(ZONE)


def due_date(now):
    return now.date() + timedelta(days=LOAN_DAYS)


def legacy_days(bill, now):
    try:
        end = int(bill.returntimestamp) if bill.isreturnbook else int(now.timestamp() * 1000)
        start = int(bill.borrowtimestamp)
        if start <= 0 or end < start:
            return None
        return max(0, (end - start + 43200000) // 86400000 - 31)
    except (TypeError, ValueError):
        return None


def overdue_days(loan, bill, now):
    if loan is None or loan.legacy_batch:
        return legacy_days(bill, now) if bill else None
    end = loan.pending_on or loan.returned_on or now.date()
    return max(0, (end - loan.due_on).days)


def check_eligibility(reader, book, now):
    # 持有账号锁后读最新状态，待审批的书仍占库存和借阅额度。
    pairs = owned(bookBorrow, reader).with_for_update().all()
    total = same = 0
    for (row, loan), title in zip(pairs, catalog_for(pairs)):
        count = max(0, row.borrownum or 0) + max(0, row.returnnum or 0)
        total += count
        if title and title.bid == book.bid:
            same += count
    if total >= MAX_ACTIVE:
        raise LoanError("最多同时借阅 5 册，待审核图书仍计入额度", code="limit")
    if same >= MAX_PER_BOOK:
        raise LoanError("同一图书最多同时借阅 2 册", code="book_limit")
    bills = owned(bookDefaultRecord, reader).filter(bookDefaultRecord.isreturnbook == 0).with_for_update()
    if any((overdue_days(loan, bill, now) or 0) > 0 for bill, loan in bills):
        raise LoanError("有逾期未还图书，请先处理", code="overdue")

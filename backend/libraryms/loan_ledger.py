"""每次借出一册。原三张表保留为兼容现有页面和统计的记录。"""
from uuid import uuid4

from libraryms import db
from libraryms.models import bookBorrow, bookBorrowHistory, bookDefaultRecord


def new_number():
    return "BR" + uuid4().hex


class LoanRecord(db.Model):
    __tablename__ = "loan_records"

    loan_id = db.Column(db.String(34), primary_key=True, default=new_number)
    title = db.Column(db.String(50))
    reader_name = db.Column(db.String(30))
    borrowed_on = db.Column(db.Date)
    due_on = db.Column(db.Date)
    returned_on = db.Column(db.Date)
    copies = db.Column(db.Integer, nullable=False, default=1)
    # 只有全部审核通过才解除当前借阅关联，旧库多册合并记录不能虚构出借时间。
    active_id = db.Column(db.Integer, db.ForeignKey(bookBorrow.id, ondelete="SET NULL"), unique=True)
    history_id = db.Column(db.Integer, db.ForeignKey(bookBorrowHistory.id, ondelete="SET NULL"), unique=True)
    bill_id = db.Column(db.Integer, db.ForeignKey(bookDefaultRecord.id, ondelete="SET NULL"), unique=True)


def issue_one(reader, book, now, due):
    """由调用者在同一笔库存事务内提交。"""
    common = dict(borrowusr=reader.username, name=book.name, borrowdate=now.date().isoformat())
    active = bookBorrow(**common, shouldreturndate=due.isoformat(), borrownum=1, returnnum=0, ischecking=0)
    history = bookBorrowHistory(**common, returndate="")
    bill = bookDefaultRecord(**common, shouldreturndate=due.isoformat(), number=1,
                             borrowtimestamp=str(int(now.timestamp() * 1000)), isreturnbook=0, ispayfine=0)
    db.session.add_all([active, history, bill])
    db.session.flush()
    loan = LoanRecord(title=book.name, reader_name=reader.username, borrowed_on=now.date(),
                      due_on=due, active_id=active.id, history_id=history.id, bill_id=bill.id)
    db.session.add(loan)
    db.session.flush()
    return loan

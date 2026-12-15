"""每次借出一册。原三张表保留为兼容现有页面和统计的记录。"""
from uuid import uuid4

from libraryms import db
from libraryms.account_security import account_key
from libraryms.models import bookitem, bookBorrow, bookBorrowHistory, bookDefaultRecord


def new_number():
    return "BR" + uuid4().hex


class LoanRecord(db.Model):
    __tablename__ = "loan_records"

    loan_id = db.Column(db.String(34), primary_key=True, default=new_number)
    book_id = db.Column(db.Integer, db.ForeignKey(bookitem.bid, ondelete="SET NULL"), index=True)
    title = db.Column(db.String(50))
    __table_args__ = (db.Index("ix_loan_owner", "reader_role", "reader_id"),)
    reader_role = db.Column(db.String(8))
    reader_id = db.Column(db.Integer)
    reader_name = db.Column(db.String(30))
    borrowed_on = db.Column(db.Date)
    due_on = db.Column(db.Date)
    returned_on = db.Column(db.Date)
    pending_on = db.Column(db.Date)
    legacy_batch = db.Column(db.String(32), index=True)
    issue = db.Column(db.String(100))
    request_key = db.Column(db.String(64), unique=True)
    version = db.Column(db.Integer, nullable=False, default=0)
    copies = db.Column(db.Integer, nullable=False, default=1)
    # 只有全部审核通过才解除当前借阅关联，旧库多册合并记录不能虚构出借时间。
    active_id = db.Column(db.Integer, db.ForeignKey(bookBorrow.id, ondelete="SET NULL"), unique=True)
    history_id = db.Column(db.Integer, db.ForeignKey(bookBorrowHistory.id, ondelete="SET NULL"), unique=True)
    bill_id = db.Column(db.Integer, db.ForeignKey(bookDefaultRecord.id, ondelete="SET NULL"), unique=True)


def issue_one(reader, book, now, due, request_key=None):
    """由调用者在同一笔库存事务内提交。"""
    common = dict(borrowusr=reader.username, name=book.name, borrowdate=now.date().isoformat())
    active = bookBorrow(**common, shouldreturndate=due.isoformat(), borrownum=1, returnnum=0, ischecking=0)
    history = bookBorrowHistory(**common, returndate="")
    bill = bookDefaultRecord(**common, shouldreturndate=due.isoformat(), number=1,
                             borrowtimestamp=str(int(now.timestamp() * 1000)), isreturnbook=0, ispayfine=0)
    db.session.add_all([active, history, bill])
    db.session.flush()
    role, uid = account_key(reader)
    loan = LoanRecord(request_key=request_key, reader_role=role, reader_id=uid, book_id=book.bid,
                      title=book.name, reader_name=reader.username, borrowed_on=now.date(),
                      due_on=due, active_id=active.id, history_id=history.id, bill_id=bill.id)
    db.session.add(loan)
    db.session.flush()
    return loan

class LoanError(Exception):
    def __init__(self, message, status=409, **details):
        super().__init__(message)
        self.status = status
        self.details = details


def resolve_book(data):
    """旧客户端没有编号时也必须唯一匹配，绝不取同名记录中的第一本。"""
    bid = data.get("book_id")
    if bid is not None:
        if type(bid) is not int or bid < 1:
            raise LoanError("图书编号无效", 400)
        query = bookitem.query.filter_by(bid=bid)
    elif data.get("isbn"):
        query = bookitem.query.filter_by(isbn=data["isbn"])
    elif data.get("name"):
        query = bookitem.query.filter_by(name=data["name"])
    else:
        raise LoanError("缺少图书编号", 400)
    books = query.limit(2).all()
    if not books:
        raise LoanError("未找到该书", 404)
    book = books[0]
    if len(books) != 1 or any(data.get(k) and data[k] != getattr(book, k) for k in ("name", "isbn")):
        raise LoanError("书目信息不唯一或已变化，请从馆藏刷新后重试")
    return book


def unique_titles(books):
    by_name = {}
    for book in books:
        by_name[book.name] = book if book.name not in by_name else None
    return by_name


def catalog_for(pairs):
    """批量查询流水引用的馆藏。已关联但下架的图书不能回退为其他同名版本。"""
    ids = {loan.book_id for _, loan in pairs if loan and loan.book_id}
    names = {row.name for row, loan in pairs if not loan and row.name}
    books = bookitem.query.filter(db.or_(bookitem.bid.in_(ids), bookitem.name.in_(names))).all()
    by_id = {book.bid: book for book in books}
    by_name = unique_titles(books)
    return [by_id.get(loan.book_id) if loan else by_name.get(row.name) for row, loan in pairs]

LINKS = {bookBorrow: LoanRecord.active_id, bookBorrowHistory: LoanRecord.history_id,
         bookDefaultRecord: LoanRecord.bill_id}


def linked(model):
    return db.session.query(model, LoanRecord).outerjoin(LoanRecord, LINKS[model] == model.id)


def owned(model, reader):
    """流水按角色和账号主键隔离。只对尚未迁移的旧行按账号名兼容读取。"""
    role, uid = account_key(reader)
    return linked(model).filter(db.or_(
        db.and_(LoanRecord.reader_role == role, LoanRecord.reader_id == uid),
        db.and_(LoanRecord.loan_id.is_(None), model.borrowusr == reader.username),
    ))


def lock_reader(reader):
    # 同一账号的借入请求先串行检查限额，再按图书编号更新库存。
    role, uid = account_key(reader)
    model = type(reader)
    key = model.aid if role == "admin" else model.nid
    query = model.query.filter(key == uid)
    if db.engine.dialect.name == "sqlite":
        # SQLite 忽略 FOR UPDATE，先取得写锁，避免并行请求读到同一份可借额度。
        query.update({key: key}, synchronize_session=False)
    row = query.with_for_update().populate_existing().first()
    if not row or row.username != reader.username:
        raise LoanError("账号状态已变化，请重新登录", 401)
    return row

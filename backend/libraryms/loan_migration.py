"""增量建立新旧记录之间的关联。只写 loan_records，从不重写原借阅和库存。"""
from collections import Counter, defaultdict
from datetime import date
from uuid import uuid4

import click
from sqlalchemy import inspect

from libraryms import app, db
from libraryms.loan_ledger import LoanRecord, unique_titles
from libraryms.models import adminusr, normalusr, bookitem, bookBorrow, bookBorrowHistory, bookDefaultRecord


def parse_day(value):
    try:
        y, m, d = map(int, value.split("-"))
        return date(y, m, d)
    except (ValueError, AttributeError, TypeError):
        return None


def candidates(existing, *, titles=None):
    books = unique_titles(bookitem.query.with_entities(bookitem.bid, bookitem.name).all())
    users = defaultdict(list)
    for role, model, key in (("reader", normalusr, normalusr.nid), ("admin", adminusr, adminusr.aid)):
        for name, uid in db.session.query(model.username, key):
            users[name].append((role, uid))

    groups = defaultdict(lambda: defaultdict(list))
    # 每个旧主键最多认领一次。重复同日借阅或缺失时间时不按查询顺序配对。
    for field, model in (("active_id", bookBorrow), ("history_id", bookBorrowHistory),
                         ("bill_id", bookDefaultRecord)):
        query = model.query
        if titles is not None:
            query = query.filter(model.name.in_(titles))
        if existing:
            query = query.outerjoin(LoanRecord, getattr(LoanRecord, field) == model.id).filter(
                LoanRecord.loan_id.is_(None))
        for row in query:
            groups[(row.borrowusr, row.name, parse_day(row.borrowdate))][field].append(row)

    for (name, title, start), rows in groups.items():
        owner = users[name][0] if name and len(users[name]) == 1 else (None, None)
        book = books.get(title) if title else None
        base = dict(title=title, reader_name=name, reader_role=owner[0], reader_id=owner[1],
                    borrowed_on=start, book_id=book.bid if book else None)
        if any(len(values) != 1 for values in rows.values()) or not start:
            for field, values in rows.items():
                for row in values:
                    yield LoanRecord(**base, **{field: row.id}, issue="重复记录或借出日期无效")
            continue

        active = next(iter(rows.get("active_id", ())), None)
        history = next(iter(rows.get("history_id", ())), None)
        bill = next(iter(rows.get("bill_id", ())), None)
        due = parse_day((active or bill).shouldreturndate) if active or bill else None
        end = parse_day(history.returndate) if history else None
        copies = (active.borrownum or 0) + (active.returnnum or 0) if active else (bill.number if bill else 1)
        issue = None
        if not owner[0]:
            issue = "账号缺失或重名"
        elif not book:
            issue = "书目缺失或重名"
        elif not history or not bill or not due or not copies or copies < 1:
            issue = "记录或借期不完整"
        elif (due < start or (end and end < start) or bill.number != copies or
              parse_day(bill.shouldreturndate) != due or bill.isreturnbook != int(active is None)
              or bool(end) != (active is None) or (active and bool(history.returndate))):
            issue = "借还状态、册数或日期冲突"
        elif active and ((active.borrownum or 0) < 0 or (active.returnnum or 0) < 0 or
                         (active.ischecking == 1) != bool(active.returnnum)):
            issue = "申请状态异常"
        yield LoanRecord(**base, **{k: v[0].id for k, v in rows.items()}, due_on=due, returned_on=end,
                         copies=copies or 1, issue=issue)


def bind_legacy_titles(*names):
    """在书名能唯一指向的版本变化前，固定相关旧流水的归属。由调用方提交。"""
    titles = {name for name in names if name}
    if not titles:
        return
    batch = uuid4().hex
    for entry in candidates(True, titles=titles):
        entry.legacy_batch = batch
        db.session.add(entry)
    db.session.flush()


def migrate(apply=False, undo=None):
    exists = inspect(db.session.connection()).has_table(LoanRecord.__tablename__)
    if undo:
        if not exists:
            raise click.ClickException("尚未建立借阅流水表")
        query = LoanRecord.query.filter_by(legacy_batch=undo)
        if not query.count() or query.filter(LoanRecord.version != 0).first():
            raise click.ClickException("批次不存在或已有借阅状态变更，不能自动撤回")
        count = query.filter_by(version=0).delete(synchronize_session=False)
        db.session.commit()
        return f"撤回 {count} 条关联，原始借还记录保持不变"

    rows = list(candidates(exists))
    notes = Counter(row.issue for row in rows if row.issue)
    report = f"待新增 {len(rows)} 条，待核对 {sum(notes.values())} 条"
    for reason, count in notes.items():
        report += f"\n{reason} {count} 条"
    if not apply:
        db.session.rollback()
        return "仅预演，" + report
    if not exists:
        LoanRecord.__table__.create(db.session.connection(), checkfirst=True)
    batch = uuid4().hex
    for row in rows:
        row.legacy_batch = batch
    db.session.add_all(rows)
    db.session.commit()
    return report + (f"\n批次 {batch}" if rows else "")


@app.cli.command("migrate-loans")
@click.option("--apply", is_flag=True, help="创建缺失的流水表并写入关联。")
@click.option("--undo", metavar="BATCH", help="仅撤回未发生后续操作的指定迁移批次。")
def migrate_loans(apply, undo):
    """预演或执行借阅流水关联迁移。执行和撤回期间暂停借还写入。"""
    if apply and undo:
        raise click.UsageError("--apply 与 --undo 不能同时使用")
    click.echo(migrate(apply, undo))

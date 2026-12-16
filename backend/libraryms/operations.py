"""馆务扩展表及管理端事务辅助函数。所有业务时间按北京时间保存。"""

from functools import wraps
import json

import click
from flask import g, jsonify, request
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from libraryms import app, db
from libraryms.catalog_actions import AdminOperationLog, CatalogError
from libraryms.loan_policy import clock


class ImportBatch(db.Model):
    __tablename__ = "book_import_batch"
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False)
    operator = db.Column(db.String(30), nullable=False)
    filename = db.Column(db.String(180), nullable=False)
    total = db.Column(db.Integer, nullable=False)
    imported = db.Column(db.Integer, nullable=False)
    failed = db.Column(db.Integer, nullable=False)
    covers = db.Column(db.Integer, nullable=False)


class ImportDetail(db.Model):
    __tablename__ = "book_import_detail"
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey("book_import_batch.id"), index=True, nullable=False)
    position = db.Column(db.Integer, nullable=False)
    isbn = db.Column(db.String(60))
    name = db.Column(db.String(80))
    status = db.Column(db.String(20), nullable=False)
    reason = db.Column(db.String(150))
    book_id = db.Column(db.Integer)


class StockPolicy(db.Model):
    __tablename__ = "stock_policy"
    id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    threshold = db.Column(db.Integer, nullable=False)


class StockAdjustment(db.Model):
    __tablename__ = "stock_adjustment"
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False)
    operator = db.Column(db.String(30), nullable=False)
    book_id = db.Column(db.Integer, index=True, nullable=False)
    name = db.Column(db.String(50))
    isbn = db.Column(db.String(60))
    previous = db.Column(db.Integer, nullable=False)
    current = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(30), nullable=False)
    note = db.Column(db.String(240), nullable=False)


class Reminder(db.Model):
    __tablename__ = "overdue_reminder"
    id = db.Column(db.Integer, primary_key=True)
    loan_id = db.Column(db.String(34), nullable=False)
    sent_on = db.Column(db.Date, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False)
    operator = db.Column(db.String(30), nullable=False)
    username = db.Column(db.String(30), nullable=False)
    name = db.Column(db.String(50))
    isbn = db.Column(db.String(60))
    days = db.Column(db.Integer, nullable=False)
    due = db.Column(db.Date, nullable=False)
    __table_args__ = (db.UniqueConstraint("loan_id", "sent_on", name="uq_reminder_loan_day"),)


class Notification(db.Model):
    __tablename__ = "user_notification"
    id = db.Column(db.Integer, primary_key=True)
    reader_id = db.Column(db.Integer, nullable=False, index=True)
    reader_role = db.Column(db.String(8), nullable=False)
    reminder_id = db.Column(db.Integer, db.ForeignKey("overdue_reminder.id"), nullable=False, unique=True)
    read_at = db.Column(db.DateTime)


class IndexSyncLog(db.Model):
    __tablename__ = "index_sync_log"
    id = db.Column(db.Integer, primary_key=True)
    mode = db.Column(db.String(12), nullable=False)
    admin_id = db.Column(db.Integer)
    operator = db.Column(db.String(30), nullable=False)
    started_at = db.Column(db.DateTime, nullable=False)
    finished_at = db.Column(db.DateTime)
    duration_ms = db.Column(db.Integer)
    status = db.Column(db.String(12), nullable=False, index=True)
    reason = db.Column(db.String(180))
    retry_at = db.Column(db.DateTime)
    coverage = db.Column(db.Text)


@app.cli.command("init-operations")
def setup_operations():
    """升级现有数据库，仅创建缺失的馆务扩展表。"""
    from libraryms.catalog_actions import PendingCover, upgrade_log
    for model in (AdminOperationLog, PendingCover, ImportBatch, ImportDetail,
                  StockPolicy, StockAdjustment, Reminder, Notification, IndexSyncLog):
        model.__table__.create(db.engine, checkfirst=True)
    upgrade_log()
    click.echo("馆务、操作日志和索引同步记录表已就绪。")


def now():
    return clock().replace(tzinfo=None)


def audit(action, *, result="success", operator=None, book_id=None, isbn=None, **details):
    from datetime import datetime, timezone
    uid, name = operator or (g.account.aid, g.account.username)
    db.session.add(AdminOperationLog(
        admin_id=uid, admin_name=name, action=action, result=result, book_id=book_id, isbn=isbn,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        changes=json.dumps(details, ensure_ascii=False)))


def paginate(rows, total=None):
    if total is None:
        total = len(rows)
    pages = max(1, (total+9)//10)
    page = min(pages, max(1, request.args.get("page", 1, type=int)))
    return dict(items=rows[(page-1)*10:page*10], page=page, pages=pages, total=total)


def serial(row):
    return {c.name: (getattr(row, c.name).isoformat() if hasattr(getattr(row, c.name), "isoformat")
                     else getattr(row, c.name)) for c in row.__table__.columns}


def api(handler):
    """写入必须明确使用日常库，返回的异常不泄漏数据库内容。"""
    @wraps(handler)
    def dispatch(*args, **kwargs):
        try:
            source = request.args.get("source", "live")
            if source not in ("live", "sample"):
                raise CatalogError("数据源不存在")
            if request.method == "POST":
                if request.content_length and request.content_length > 80 * 1024 * 1024:
                    raise CatalogError("请求过大，请拆分文件", 413)
                data = request.get_json(silent=True) if request.is_json else request.form
                if not isinstance(data, dict):
                    raise CatalogError("请求格式无效")
                if source != "live" or data.get("source") != "live":
                    raise CatalogError("模拟数据仅供查看", 403)
                return jsonify(handler(data, *args, **kwargs))
            if source == "sample" and handler.__name__ not in ("admin_stock", "admin_overdue"):
                raise CatalogError("模拟数据没有操作记录", 403)
            return jsonify(handler(*args, **kwargs))
        except CatalogError as exc:
            db.session.rollback()
            return jsonify(msg=str(exc)), exc.status
        except IntegrityError:
            db.session.rollback()
            return jsonify(msg="记录已被处理，请刷新核对"), 409
        except (SQLAlchemyError, OSError):
            db.session.rollback()
            return jsonify(msg="操作未完成，请检查馆务数据表和文件目录"), 503
    return dispatch

"""读者行为与模拟批次分表。客户端只能报告页面交互，借阅和收藏由业务事务产生。"""
import time
from typing import Annotated, Literal
from uuid import uuid4

import click
from flask import current_app, jsonify, request
from flask_jwt_extended import get_jwt, jwt_required
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from libraryms import app, db
from libraryms.account_access import session_account
from libraryms.models import bookitem, normalusr


class ReaderEvent(db.Model):
    __tablename__ = "recommendation_event"
    __table_args__ = (
        db.UniqueConstraint("reader_id", "event_key", name="uq_recommendation_event"),
        db.Index("ix_recommendation_time", "reader_id", "timestamp_ms", "id"),
    )
    id = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True)
    reader_id = db.Column(db.Integer, db.ForeignKey(normalusr.nid, ondelete="CASCADE"), nullable=False)
    event_key = db.Column(db.String(72), nullable=False)
    timestamp_ms = db.Column(db.BigInteger, nullable=False)
    action = db.Column(db.String(24), nullable=False)
    source = db.Column(db.String(16), nullable=False)
    session_id = db.Column(db.String(32))
    isbn = db.Column(db.String(60))
    results = db.Column(db.JSON)


@app.cli.command("init-recommendations")
def init_recommendations():
    """只补建读者推荐事件表，可重复执行。"""
    ReaderEvent.__table__.create(db.engine, checkfirst=True)
    click.echo("推荐事件表已就绪。")


def enabled():
    # 旧数据库升级前不阻塞借阅、收藏。使用当前连接检查，避免嵌套事务。
    return (current_app.config.get("RECOMMEND_EVENTS_ENABLED", True)
            and inspect(db.session.connection()).has_table(ReaderEvent.__tablename__))


def event(reader_id, action, source, **fields):
    return ReaderEvent(reader_id=reader_id, action=action, source=source,
                       timestamp_ms=time.time_ns() // 1_000_000,
                       event_key=fields.pop("event_key", uuid4().hex), **fields)


def record_books(reader, action, codes, *, key=None):
    """只加入当前事务，借还和收藏失败时一并回滚。"""
    if not isinstance(reader, normalusr) or not codes or not enabled():
        return
    codes = set(filter(None, codes))
    if action in {"collect", "uncollect"}:
        codes = {isbn for isbn, in db.session.query(bookitem.isbn).filter(bookitem.isbn.in_(codes))}
    for isbn in sorted(codes):
        fields = {"event_key": key} if key else {}
        db.session.add(event(reader.nid, action, "library", isbn=isbn, **fields))


def record_shortage(reader, isbn, digest):
    """借阅回滚后仅记录缺货意愿。相同请求重试或采集异常不能改变借阅错误响应。"""
    try:
        record_books(reader, "borrow_rejected", [isbn], key="stock:" + digest)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.warning("未能记录缺货事件")


Identifier = Annotated[str, Field(pattern="^[0-9a-f]{32}$")]
BookID = Annotated[int, Field(gt=0, le=2147483647)]


class Interaction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    event_id: Identifier
    session_id: Identifier
    action: Literal["search", "impression", "view"]
    source: Literal["catalog", "keyword", "semantic", "hybrid", "recommend"]
    book_ids: list[BookID] = Field(max_length=100)


def _receive(reader, data):
    ids = data.book_ids
    if (len(set(ids)) != len(ids) or (data.action == "view" and len(ids) != 1)
            or (data.action == "impression" and not ids)
            or (data.action == "search" and (ids or data.source in {"catalog", "recommend"}))):
        return jsonify(msg="事件与书目不匹配"), 400

    # 不采集关键词、对话文本、账号名或客户端时间。只解析本次展示的正式书目。
    lookup = dict(db.session.query(bookitem.bid, bookitem.isbn).filter(bookitem.bid.in_(ids)).all()) if ids else {}
    if any(not lookup.get(i) for i in ids):
        return jsonify(msg="无效书目"), 400
    fields = dict(event_key="web:" + data.event_id, session_id=data.session_id)
    if data.action == "view":
        fields["isbn"] = lookup[ids[0]]
    elif data.action == "impression":
        fields["results"] = [lookup[i] for i in ids]
    uid = reader.nid
    db.session.add(event(uid, data.action, data.source, **fields))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        previous = ReaderEvent.query.filter_by(reader_id=uid, event_key=fields["event_key"]).first()
        if previous is None:
            raise
        if (previous.action != data.action or previous.source != data.source
                or any(getattr(previous, k) != v for k, v in fields.items())):
            return jsonify(msg="事件编号冲突"), 409
    return "", 204


@app.post("/api/recommendations/events")
@jwt_required()
def recommendation_event():
    if request.content_length and request.content_length > 8192:
        return jsonify(msg="事件过大"), 413
    try:
        account = session_account(get_jwt())
        if not account:
            return jsonify(msg="请重新登录"), 401
        reader, security = account
        if security.role != "reader":
            return jsonify(msg="仅限读者"), 403
        data = Interaction.model_validate(request.get_json(silent=True))
        if not enabled():
            return "", 204
        return _receive(reader, data)
    except ValidationError:
        return jsonify(msg="事件格式错误"), 400
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(msg="事件暂未保存"), 503

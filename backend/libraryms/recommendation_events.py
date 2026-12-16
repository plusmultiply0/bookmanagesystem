"""读者行为与模拟批次分表。客户端只能报告页面交互，借阅和收藏由业务事务产生。"""
import time
from collections import Counter
from datetime import datetime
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
from recommendation.events import ZONE, reader_history
from recommendation.profile import Book, Interests, build_profile
from recommendation.signals import ProfileConfig

DEMO_PREFIX = "demo:activity:v1:"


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


def _reader_profile(reader_id, cutoff, config):
    # 仅加载该读者涉及的书目。ISBN 不唯一时无法确认归属，不将其解释为任何一本。
    codes = db.session.query(ReaderEvent.isbn).filter_by(reader_id=reader_id)
    rows = db.session.query(bookitem.isbn, bookitem.type, bookitem.author).filter(
        bookitem.isbn.in_(codes)).all()
    counts = Counter(row.isbn for row in rows)
    books = {code: Book(category, author=author) for code, category, author in rows
             if code and counts[code] == 1}
    catalog = {code: book.available_on for code, book in books.items()}
    events, _ = reader_history(reader_id, catalog=catalog, books_only=True)
    return build_profile(f"reader:{reader_id}", events, books, cutoff, config)


def _summary(interests: Interests):
    def top(shares):
        return [{"name": name, "share": round(value, 6)} for name, value in list(shares.items())[:5]]

    return dict(book_count=len(interests.book_scores), evidence=interests.evidence,
                categories=top(interests.categories), authors=top(interests.authors))


@app.get("/api/recommendations/profile")
@jwt_required()
def recommendation_profile():
    """由当前登录会话确定读者，不接受账号和自选时间切点。"""
    try:
        account = session_account(get_jwt())
        if not account:
            return jsonify(msg="请重新登录"), 401
        reader, security = account
        if security.role != "reader":
            return jsonify(msg="仅限读者"), 403
        if request.args:
            return jsonify(msg="画像接口不接受查询参数"), 400
        if not enabled():
            return jsonify(msg="读者画像暂不可用"), 503
        config = ProfileConfig.from_env()
        cutoff = datetime.now(ZONE)
        profile = _reader_profile(reader.nid, cutoff, config)
        response = jsonify(as_of=cutoff.isoformat(timespec="milliseconds"), cold_start=profile.cold_start,
                           half_life_days=config.recommend_half_life_days, recent_days=config.recommend_recent_days,
                           history=_summary(profile.history), recent=_summary(profile.recent))
        response.headers["Cache-Control"] = "private, no-store"
        return response
    except (SQLAlchemyError, ValidationError):
        db.session.rollback()
        return jsonify(msg="读者画像暂不可用"), 503


@app.post("/api/recommendations/rerank")
@app.get("/api/recommendations")
@jwt_required()
def recommendation_shelf():
    # 借阅模块也导入采集函数，等应用初始化完成后再加载书架服务。
    from libraryms.recommendation_shelf import SessionChanged, serve
    from services.ask_limiter import AskBusy
    try:
        account = session_account(get_jwt())
        if not account:
            return jsonify(msg="请重新登录"), 401
        reader, security = account
        if security.role != "reader":
            return jsonify(msg="仅限读者"), 403
        if (set(request.args) - {"limit", "batch"} or request.content_length
                or any(len(request.args.getlist(k)) != 1 for k in request.args)):
            return jsonify(msg="推荐参数无效"), 400
        limit = request.args.get("limit", "6")
        batch = request.args.get("batch", "0")
        if limit not in {str(n) for n in range(1, 11)} or batch not in {"0", "1", "2", "3", "4"}:
            return jsonify(msg="推荐数量或批次无效"), 400
        response = jsonify(serve(reader, security.version, int(limit), int(batch),
                                 ai=request.method == "POST"))
        response.headers["Cache-Control"] = "private, no-store"
        return response
    except SessionChanged:
        return jsonify(msg="请重新登录"), 401
    except AskBusy as exc:
        return jsonify(msg="AI 精选请求过多，请稍后再试"), 429, {"Retry-After": str(exc.retry_after)}
    except (SQLAlchemyError, ValidationError):
        db.session.rollback()
        return jsonify(msg="推荐书单暂不可用"), 503

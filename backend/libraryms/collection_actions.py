"""收藏的增删以当前登录账号为边界，每批操作只提交一次。"""
from datetime import date

from flask import current_app, jsonify
from flask_jwt_extended import get_jwt
from itsdangerous import BadData, URLSafeTimedSerializer
from sqlalchemy.orm import joinedload

from libraryms import db
from libraryms.collection_date import CollectionDate, new_collection
from libraryms.models import bookCollect, bookitem
from libraryms.recommendation_events import record_books


def _receipts():
    secret = current_app.config.get("JWT_SECRET_KEY") or current_app.secret_key
    return URLSafeTimedSerializer(secret, salt="library-collection-undo")


def _restore(account, token):
    if not isinstance(token, str):
        return jsonify(msg="撤销凭据无效"), 400
    try:
        receipt = _receipts().loads(token, max_age=60)
    except BadData:
        return jsonify(msg="撤销已过期，请重新收藏"), 410
    if receipt["session"] != get_jwt()["jti"] or receipt["user"] != account.username:
        return jsonify(msg="请使用原登录账号撤销"), 403

    db.session.refresh(account, with_for_update=True)
    dates = receipt["books"]
    isbns = list(dates)
    current = (bookCollect.query.filter(bookCollect.username == account.username,
                                        bookCollect.isbn.in_(isbns)).first())
    available = db.session.query(bookitem.isbn).filter(bookitem.isbn.in_(isbns)).distinct().count()
    if current or available != len(isbns):
        db.session.rollback()
        return jsonify(msg="书目或收藏已变化，请刷新后核对"), 409

    for isbn, saved_on in dates.items():
        record = bookCollect(username=account.username, isbn=isbn)
        if saved_on:
            record.date_record = CollectionDate(saved_on=date.fromisoformat(saved_on))
        db.session.add(record)
    record_books(account, "collect", isbns)
    db.session.commit()
    return jsonify(restored=dates)


def change_collections(account, data):
    if "undoToken" in data:
        return _restore(account, data["undoToken"])
    username = account.username
    remove = data.get("isCollect")
    batch = "isbns" in data
    values = data["isbns"] if batch else [data.get("isbn")]
    if (type(remove) is not bool or not isinstance(values, list) or not values
            or (batch and (not remove or "isbn" in data))
            or any(not isinstance(isbn, str) or not isbn.strip() or len(isbn) > 60 for isbn in values)):
        return jsonify(msg="请选择有效的收藏图书"), 400

    # 同一账号的并发请求串行检查，避免重复加入或只删除部分选中项。
    db.session.refresh(account, with_for_update=True)
    isbns = set(values)
    records = (bookCollect.query.options(joinedload(bookCollect.date_record))
               .filter(bookCollect.username == username, bookCollect.isbn.in_(isbns)).all())
    if not remove:
        if not records:
            db.session.add(new_collection(username, values[0]))
            record_books(account, "collect", values)
        db.session.commit()
        return jsonify(msg="collect ok！")

    if batch and {row.isbn for row in records} != isbns:
        db.session.rollback()
        return jsonify(msg="收藏已变化，请刷新后重新选择"), 409
    dates = {}
    for row in records:
        dates[row.isbn] = row.date_record.saved_on.isoformat() if row.date_record else None
        db.session.delete(row)
    # 只接受当前会话中由服务端签发的原始日期，旧收藏仍保持未知。
    token = _receipts().dumps({"user": username, "session": get_jwt()["jti"], "books": dates}) if dates else None
    record_books(account, "uncollect", dates)
    db.session.commit()
    return jsonify(msg="cancel collect ok！", removed=len(dates), undoToken=token)

"""收藏的增删以当前登录账号为边界，每批操作只提交一次。"""
from flask import jsonify
from sqlalchemy.orm import joinedload

from libraryms import db
from libraryms.collection_date import new_collection
from libraryms.models import bookCollect


def change_collections(account, data):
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
        db.session.commit()
        return jsonify(msg="collect ok！")

    if batch and {row.isbn for row in records} != isbns:
        db.session.rollback()
        return jsonify(msg="收藏已变化，请刷新后重新选择"), 409
    for row in records:
        db.session.delete(row)
    db.session.commit()
    return jsonify(msg="cancel collect ok！", removed=len({row.isbn for row in records}))

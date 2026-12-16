"""正式馆藏及待审书目的管理操作，日志与业务数据在同一事务中提交。"""

from base64 import b64encode
from datetime import date, datetime, timezone
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import click
from flask import current_app, g, jsonify, request
from PIL import Image, ImageOps
from sqlalchemy.dialects.mysql import MEDIUMBLOB
from sqlalchemy.exc import SQLAlchemyError

from libraryms import app, db
from libraryms.catalog import revision
from libraryms.loan_ledger import LoanRecord, linked
from libraryms.loan_migration import bind_legacy_titles
from libraryms.loan_service import book_details
from libraryms.models import bookBorrow, bookCollect, bookitem, booknewitem
from scripts.book_import.preview import isbn13

PICS = Path(__file__).resolve().parents[1] / "pics"
LIMIT = 5 * 1024 * 1024
FIELDS = {"name": 50, "author": 50, "publish": 40, "type": 30, "intro": 3000, "pubdate": 30, "price": 20}


class AdminOperationLog(db.Model):
    __tablename__ = "admin_operation_log"
    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, nullable=False)
    admin_name = db.Column(db.String(30), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False)
    action = db.Column(db.String(30), nullable=False)
    result = db.Column(db.String(12), nullable=False, server_default="success")
    book_id = db.Column(db.Integer, index=True)
    pending_id = db.Column(db.Integer)
    isbn = db.Column(db.String(60))
    changes = db.Column(db.Text, nullable=False)


class PendingCover(db.Model):
    __tablename__ = "book_pending_cover"
    pending_id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    content = db.Column(db.LargeBinary().with_variant(MEDIUMBLOB(), "mysql"), nullable=False)


@app.cli.command("init-catalog")
def init_catalog():
    """仅补建馆藏操作日志和待审封面表。"""
    for table in (AdminOperationLog, PendingCover):
        table.__table__.create(db.engine, checkfirst=True)
    upgrade_log()
    click.echo("馆藏管理表已就绪。")


def upgrade_log():
    """旧表只记录成功的已提交操作，保留原有记录和编号。"""
    from sqlalchemy import inspect, text
    columns = inspect(db.engine).get_columns(AdminOperationLog.__tablename__)
    if not any(c["name"] == "result" for c in columns):
        with db.engine.begin() as conn:
            conn.execute(text("ALTER TABLE admin_operation_log ADD COLUMN result VARCHAR(12) "
                              "NOT NULL DEFAULT 'success'"))


class CatalogError(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


def fields(data, original=None):
    values = {}
    for key, limit in FIELDS.items():
        value = data.get(key, getattr(original, key, ""))
        if key == "price" and type(value) in (int, float):
            value = str(value)
        if value is None:
            value = ""
        if not isinstance(value, str) or len(value.strip()) > limit:
            raise CatalogError("请检查书目字段格式和长度")
        values[key] = value.strip()
    if not values["name"]:
        raise CatalogError("请填写书名")
    if values["price"] and not re.fullmatch(r"[0-9]{1,16}(\.[0-9]{1,2})?", values["price"]):
        raise CatalogError("价格须为非负数，最多保留两位小数")
    if values["pubdate"]:
        try:
            if not re.fullmatch(r"[0-9]{4}(-[0-9]{1,2}){0,2}", values["pubdate"]):
                raise ValueError
            parts = [int(v) for v in values["pubdate"].split("-")]
            date(*(parts + [1] * (3-len(parts))))
        except ValueError as exc:
            raise CatalogError("出版日期请填写有效的年、年月或年月日") from exc
    count = data.get("number", getattr(original, "number", 0))
    if type(count) not in (str, int) or not re.fullmatch(r"[0-9]{1,9}", str(count)):
        raise CatalogError("可借库存须为非负整数")
    return dict(values, number=int(count))


def read_cover(upload):
    if upload is None:
        return None
    content = upload.stream.read(LIMIT+1)
    if len(content) > LIMIT:
        raise CatalogError("封面不能超过 5 MB")
    try:
        with Image.open(BytesIO(content), formats=["JPEG", "PNG", "WEBP"]) as im:
            if im.width * im.height > 16_000_000 or getattr(im, "is_animated", False):
                raise CatalogError("请上传不超过 1600 万像素的静态封面")
            im.thumbnail((1200, 1600))
            result = BytesIO()
            ImageOps.exif_transpose(im).convert("RGB").save(result, "JPEG", quality=90)
            return result.getvalue()
    except (ValueError, OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise CatalogError("封面必须是有效的 JPG、PNG 或 WebP 图片") from exc


def pending_books():
    covers = {}
    for image in PendingCover.query:
        with Image.open(BytesIO(image.content)) as im:
            im.thumbnail((120, 160))
            buf = BytesIO()
            im.save(buf, "JPEG")
            covers[image.pending_id] = "data:image/jpeg;base64," + b64encode(buf.getvalue()).decode()
    return [dict(book_details(b), preview=covers.get(b.bid), valid_isbn=bool(isbn13(b.isbn)))
            for b in booknewitem.query.order_by(booknewitem.bid.desc())]


def commit(cover, isbn):
    commit_covers({isbn: cover} if cover else {})


def commit_covers(images):
    if not images:
        db.session.commit()
        return
    if any(not re.fullmatch(r"[0-9Xx-]{10,22}", isbn or "") for isbn in images):
        raise CatalogError("请先核对封面对应的 ISBN")
    db.session.flush()
    folder = Path(current_app.config.get("CATALOG_PICS", PICS))
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as temp:
        backups = {}
        try:
            for isbn, content in images.items():
                path = folder / (isbn + ".jpg")
                new, old = Path(temp) / "new", Path(temp) / isbn
                new.write_bytes(content)
                if path.exists():
                    old.write_bytes(path.read_bytes())
                new.replace(path)
                backups[path] = old
            db.session.commit()
        except Exception:
            for path, old in backups.items():
                if old.exists():
                    old.replace(path)
                else:
                    path.unlink(missing_ok=True)
            raise


def check_code(code, exclude=None):
    # 两张表都要核对。旧书可能保存了 ISBN-10 或连字符。
    for model in (bookitem, booknewitem):
        query = db.session.query(model.bid, model.isbn).order_by(model.bid).with_for_update()
        for bid, other in query:
            if model is booknewitem and bid == exclude:
                continue
            if isbn13(other) == code:
                raise CatalogError("此 ISBN 已在正式馆藏或待审列表中", 409)


def record(action, item, previous=None, *, pending=None, cover=False):
    after = None if action in ("delete", "reject") else book_details(item)
    db.session.add(AdminOperationLog(
        admin_id=g.account.aid, admin_name=g.account.username, created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        action=action, book_id=item.bid if isinstance(item, bookitem) else None, pending_id=pending,
        isbn=item.isbn, changes=json.dumps(dict(before=previous, after=after, cover=cover), ensure_ascii=False)))


def current(data):
    bid = data.get("book_id")
    if bid is not None and (type(bid) is not int or bid < 1):
        raise CatalogError("馆藏编号无效")
    query = bookitem.query.filter_by(bid=bid) if bid else bookitem.query.filter_by(isbn=data.get("isbn"))
    books = query.with_for_update().limit(2).all() if bid or data.get("isbn") else []
    if len(books) != 1:
        raise CatalogError("未找到唯一馆藏，请刷新后重试", 409)
    book = books[0]
    if data.get("isbn", book.isbn) != book.isbn or data.get("version", revision(book)) != revision(book):
        raise CatalogError("馆藏信息或库存已变化，请刷新后重试", 409)
    return book


def change(operation, data, cover):
    if operation == "submit":
        raw = data.get("isbn")
        code = isbn13(raw) if isinstance(raw, str) else ""
        if not code:
            raise CatalogError("请填写校验码正确的 ISBN-10 或 ISBN-13")
        item = booknewitem(isbn=code, **fields(data))
        check_code(code)
        db.session.add(item)
        db.session.flush()
        if cover:
            db.session.add(PendingCover(pending_id=item.bid, content=cover))
        record("submit", item, pending=item.bid, cover=bool(cover))
        return dict(msg="已提交新书审核", pending_id=item.bid), None
    if operation == "review":
        pending = data.get("pending_id")
        if pending is not None and (type(pending) is not int or pending < 1):
            raise CatalogError("待审编号无效")
        if data.get("action") not in ("ok", "no") or not (pending or data.get("name")):
            raise CatalogError("请核对审核信息")
        query = booknewitem.query.filter_by(bid=pending) if pending else booknewitem.query.filter_by(name=data["name"])
        rows = query.with_for_update().limit(2).all()
        if len(rows) != 1:
            raise CatalogError("待审记录不唯一或已处理，请刷新后重试", 409)
        item = rows[0]
        if data.get("isbn", item.isbn) != item.isbn or data.get("name", item.name) != item.name:
            raise CatalogError("待审信息已变化", 409)
        image = db.session.get(PendingCover, item.bid)
        if image:
            db.session.delete(image)
        if data["action"] == "ok":
            code = isbn13(item.isbn)
            if not code:
                raise CatalogError("该记录的 ISBN 无效，请驳回后重新录入")
            check_code(code, exclude=item.bid)
            book = bookitem(isbn=code, **fields({}, item))
            bind_legacy_titles(book.name)
            db.session.add(book)
            db.session.flush()
            record("approve", book, pending=item.bid, cover=bool(image))
            result = dict(msg="已加入正式馆藏", book_id=book.bid)
            if image:
                cover = (image.content, code)
        else:
            record("reject", item, book_details(item), pending=item.bid)
            result = dict(msg="已驳回新书申请")
        db.session.delete(item)
        return result, cover

    book = current(data)
    before = book_details(book)
    if operation == "edit":
        updated = fields(data, book)
        if updated["number"] != book.number:
            from libraryms.inventory import adjustment_record
            adjustment_record(book, updated["number"], "馆藏编辑", "")
        if updated["name"] != book.name:
            bind_legacy_titles(book.name, updated["name"])
        for key, value in updated.items():
            setattr(book, key, value)
        record("edit", book, before, cover=bool(cover))
        return dict(msg="馆藏已更新"), (cover, book.isbn) if cover else None

    if linked(bookBorrow).filter(db.or_(LoanRecord.book_id == book.bid,
            db.and_(LoanRecord.book_id.is_(None), bookBorrow.name == book.name))).with_for_update().first():
        raise CatalogError("仍有在借或待审图书，不能删除", 409)
    if not book.isbn or bookitem.query.filter_by(isbn=book.isbn).count() != 1:
        raise CatalogError("请先核对馆藏 ISBN，避免误删其他版本的收藏", 409)
    bind_legacy_titles(book.name)
    LoanRecord.query.filter_by(book_id=book.bid).update({LoanRecord.book_id: None}, synchronize_session=False)
    for saved in bookCollect.query.filter_by(isbn=book.isbn):
        db.session.delete(saved)
    record("delete", book, before)
    db.session.delete(book)
    return dict(msg="已移除馆藏"), None


def transact(operation):
    try:
        if request.content_length and request.content_length > LIMIT + 100_000:
            raise CatalogError("上传内容过大", 413)
        if request.mimetype == "multipart/form-data" and operation in ("submit", "edit"):
            try:
                data = json.loads(request.form.get("payload", ""))
            except ValueError as exc:
                raise CatalogError("请核对表单") from exc
            cover = read_cover(request.files.get("cover"))
        else:
            data, cover = request.get_json(silent=True), None
        if not isinstance(data, dict):
            raise CatalogError("请求格式错误")
        if request.args.get("source", "live") != "live" or data.get("source", "live") != "live":
            raise CatalogError("模拟馆藏只读", 403)
        result, publication = change(operation, data, cover)
        commit(*(publication or (None, None)))
        return jsonify(result)
    except CatalogError as exc:
        db.session.rollback()
        return jsonify(msg=str(exc)), exc.status
    except (OSError, SQLAlchemyError):
        db.session.rollback()
        current_app.logger.error("馆藏操作失败，请检查馆藏表和封面目录")
        return jsonify(msg="保存失败，请检查馆藏表或封面目录后重试"), 503

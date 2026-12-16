"""批量入馆只新增。确认时重新校验目录、待审书目和文件，逐行留存结果。"""
from hashlib import sha256
import hmac
from io import BytesIO
import json
from pathlib import PurePosixPath
from zipfile import ZipFile, BadZipFile
from zlib import error as ZlibError

from flask import current_app, g, request
from werkzeug.datastructures import FileStorage

from libraryms import app, db
from libraryms.catalog_actions import CatalogError, LIMIT, commit_covers, fields, read_cover
from libraryms.loan_migration import bind_legacy_titles
from libraryms.models import bookitem, booknewitem
from libraryms.operations import api, audit, now, paginate, serial, ImportBatch, ImportDetail
from scripts.book_import.preview import isbn13, key


def images_for(codes):
    upload = request.files.get("covers")
    if not upload:
        return {}
    images, size = {}, 0
    try:
        content = upload.stream.read(64*1024*1024+1)
        if len(content) > 64*1024*1024:
            raise CatalogError("封面 ZIP 请控制在 64 MB 以内")
        with ZipFile(BytesIO(content)) as archive:
            if len(archive.infolist()) > 5000:
                raise CatalogError("ZIP 条目过多，请按批次拆分")
            for entry in archive.infolist():
                path = PurePosixPath(entry.filename.replace("\\", "/"))
                if path.is_absolute() or ".." in path.parts or ":" in entry.filename:
                    raise CatalogError("ZIP 文件路径无效")
                if entry.is_dir() or path.name.startswith(".") or "__MACOSX" in path.parts:
                    continue
                code = isbn13(path.stem)
                if not code or path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                    raise CatalogError("ZIP 中请只放按 ISBN 命名的 JPG、PNG 或 WebP 封面")
                if code not in codes:
                    continue
                size += entry.file_size
                if code in images or entry.file_size > LIMIT or size > 200 * 1024 * 1024:
                    raise CatalogError("同一 ISBN 仅可有一张封面，单张上限 5 MB，解压总量上限 200 MB")
                with archive.open(entry) as stream:
                    try:
                        images[code] = read_cover(FileStorage(stream=stream))
                    except CatalogError as exc:
                        raise CatalogError(f"{code} 封面错误，{exc}") from exc
    except (BadZipFile, OSError, EOFError, RuntimeError, ZlibError, ValueError) as exc:
        raise CatalogError("无法读取封面 ZIP，请检查文件完整性及加密设置") from exc
    return images


def report_for(rows, lock):
    names, codes = {}, {}
    for model, label in ((bookitem, "正式馆藏"), (booknewitem, "待审列表")):
        query = db.session.query(model.name, model.isbn).order_by(model.bid)
        for name, isbn in (query.with_for_update() if lock else query):
            codes[isbn13(isbn)] = (key(name), label)
            names[key(name)] = isbn
    report, candidates = [], {}
    for position, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            row = {}
        name, raw = str(row.get("name") or "").strip(), str(row.get("isbn") or "")
        code = isbn13(raw)
        entry = dict(position=position, name=name[:80], isbn=code or raw[:60])
        report.append(entry)
        try:
            if not code:
                raise CatalogError("ISBN-10 或 ISBN-13 校验失败")
            values = fields(row)
            if not values["author"]:
                raise CatalogError("缺少作者")
            if "number" not in row:
                raise CatalogError("缺少可借库存")
        except CatalogError as exc:
            entry.update(status="error", reason=str(exc))
            continue
        title = key(name)
        if code in codes:
            other, location = codes[code]
            if title == other:
                entry.update(status="duplicate", reason=f"{location}已有此 ISBN")
            else:
                entry.update(status="conflict", reason=f"此 ISBN 在{location}对应其他书名")
            continue
        if title in names:
            entry.update(status="edition", reason=f"同名书 ISBN {names[title] or '未知'}，请核对版本")
        else:
            entry.update(status="new", reason="通过校验")
        candidates[position] = dict(values, isbn=code)
        codes[code] = title, "本批次"
        names[title] = code
    return report, candidates


def process(data, confirm):
    if not request.is_json:
        try:
            payload = request.files["payload"].read(12*1024*1024+1)
            if len(payload) > 12*1024*1024:
                raise CatalogError("书目文件过大，请分批导入")
            data = json.loads(payload)
        except (ValueError, KeyError) as exc:
            raise CatalogError("请重新上传有效书目") from exc
    if not isinstance(data, dict) or data.get("source") != "live":
        raise CatalogError("仅支持日常馆藏", 403)
    rows, filename = data.get("rows"), data.get("filename")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 2000:
        raise CatalogError("每次请导入 1 至 2000 条书目")
    if not isinstance(filename, str) or not 0 < len(filename.strip()) <= 180:
        raise CatalogError("请核对书目文件名")
    images = images_for({isbn13(str(r.get("isbn"))) for r in rows if isinstance(r, dict)})
    report, candidates = report_for(rows, confirm)
    for item in report:
        item["cover"] = item["isbn"] in images
    digest = {code: sha256(content).hexdigest() for code, content in images.items()}
    payload = json.dumps([g.account.aid, filename, rows, report, digest], sort_keys=True, ensure_ascii=False)
    token = hmac.new(str(current_app.config["JWT_SECRET_KEY"]).encode(), payload.encode(), "sha256").hexdigest()
    if not confirm:
        return dict(items=report, token=token)
    if not hmac.compare_digest(token.encode(), str(data.get("token", "")).encode()):
        raise CatalogError("文件或馆藏已有变动，请重新预览", 409)
    selected = data.get("confirmed", [])
    editions = {i["position"] for i in report if i["status"] == "edition"}
    if not isinstance(selected, list) or any(type(i) is not int or i not in editions for i in selected):
        raise CatalogError("请重新核对同名书")
    accepted = {pos: bookitem(**values) for pos, values in candidates.items()
                if pos not in editions or pos in selected}
    if not accepted:
        raise CatalogError("没有可入馆的书目")
    bind_legacy_titles(*(b.name for b in accepted.values()))
    db.session.add_all(accepted.values())
    covers = {b.isbn: images[b.isbn] for b in accepted.values() if b.isbn in images}
    batch = ImportBatch(created_at=now(), filename=filename, operator=g.account.username,
                        total=len(rows), imported=len(accepted), covers=len(covers),
                        failed=sum(item["status"] in ("conflict", "error") for item in report))
    db.session.add(batch)
    db.session.flush()
    for item in report:
        book = accepted.get(item["position"])
        if book:
            item.update(status="imported", book_id=book.bid, reason="已入馆并保存封面" if item["cover"] else "已入馆")
        elif item["status"] == "edition":
            item.update(status="skipped", reason="未确认同名版本")
        db.session.add(ImportDetail(batch_id=batch.id, **{k: v for k, v in item.items() if k != "cover"}))
    audit("batch_import", batch_id=batch.id, imported=batch.imported, covers=batch.covers,
          skipped=batch.total-batch.imported-batch.failed, failed=batch.failed)
    result = dict(batch=serial(batch), items=report)
    commit_covers(covers)
    return result


@app.post("/api/admin/import-preview")
@api
def import_preview(data):
    return process(data, False)


@app.post("/api/admin/import-confirm")
@api
def import_confirm(data):
    return process(data, True)


@app.get("/api/admin/import-history")
@api
def import_history():
    if "id" in request.args:
        batch = ImportBatch.query.filter_by(id=request.args.get("id", type=int)).first()
        if not batch:
            raise CatalogError("批次不存在", 404)
        rows = ImportDetail.query.filter_by(batch_id=batch.id).order_by(ImportDetail.position)
        return dict(batch=serial(batch), items=[serial(row) for row in rows])
    result = paginate(ImportBatch.query.order_by(ImportBatch.id.desc()), ImportBatch.query.count())
    result["items"] = [serial(row) for row in result["items"]]
    return result

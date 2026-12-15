"""在本地只读演示站查看指定阶段的数据，不使用业务库或登录账号。"""

import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import sqlite3
from unittest.mock import patch

from flask import Flask, Response, abort, render_template, request, send_from_directory
from sqlalchemy import text

from .__main__ import DEFAULT_OUTPUT, OUTPUT_ROOT, load_verified
from .inputs import BOOK_FIELDS, STAGE_NAMES, seed_catalog

ROOT = Path(__file__).resolve().parents[2]
READER_LABELS = {
    "search": "搜索", "view": "查看详情", "borrow": "借出", "borrow_rejected": "借阅未成功",
    "collect": "收藏", "uncollect": "取消收藏", "return_request": "申请归还",
    "return_approved": "归还通过", "impression": "浏览列表",
}


def reader_page(app, users, loans, summary):
    from libraryms import db
    from libraryms.models import bookCollect, bookitem

    by_reader = defaultdict(list)
    for loan in reversed(loans):
        by_reader[loan["user_id"]].append(loan)
    most = max(users, key=lambda uid: len(by_reader[uid]))
    samples = {"借阅活跃": most}
    for loan in loans:
        if loan["status"] == "pending":
            samples.setdefault("待审批", loan["user_id"])
        elif loan["status"] == "open" and loan["overdue"]:
            samples.setdefault("逾期未还", loan["user_id"])
    for uid, user in users.items():
        if user["activity"] == "冷启动":
            samples.setdefault("冷启动", uid)

    @app.get("/demo/readers")
    def readers():
        uid = request.args.get("user", most)
        tab = request.args.get("tab", "loans")
        if uid not in users or tab not in ("loans", "saved", "events"):
            abort(404)
        saved = [c.isbn for c in bookCollect.query.filter_by(username=uid).order_by(bookCollect.id)]
        records = by_reader[uid]
        events = [json.loads(payload) for payload in db.session.execute(
            text("SELECT payload FROM sim_event WHERE user_id=:uid ORDER BY event_id DESC"),
            {"uid": uid}).scalars()]
        counts = Counter(e["action"] for e in events)
        recent = [e for e in events if e["action"] != "impression"][:50]
        codes = set(saved) | {r["isbn"] for r in records} | {e["isbn"] for e in recent if "isbn" in e}
        books = {b.isbn: b for b in bookitem.query.filter(bookitem.isbn.in_(codes))}
        tags = Counter(books[c].type for c in saved + [r["isbn"] for r in records])
        return render_template("readers.html", users=users, current=users[uid], uid=uid, tab=tab,
                               samples=samples, books=books, saved=saved, records=records,
                               events=recent, counts=counts, tags=tags.most_common(3),
                               labels=READER_LABELS, summary=summary)


def create_app(folder=DEFAULT_OUTPUT, *, catalog=None, expected_stage=None):
    batch = load_verified(folder, expected_stage=expected_stage)
    summary = batch.summary
    with patch.dict(os.environ, DATABASE_URL="sqlite://", REDIS_ENABLED="false"):
        from libraryms import db, views
        from libraryms.models import bookitem
        from libraryms.reader_seed import apply_batch
    source = catalog if catalog is not None else seed_catalog(include_details=True)
    demo = Flask(__name__, static_folder=None, template_folder=".")
    demo.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
    demo.jinja_env.globals["stage_name"] = STAGE_NAMES[batch.manifest["stage"]]
    db.init_app(demo)
    with demo.app_context():
        if str(db.engine.url) != "sqlite://":
            raise RuntimeError("演示只允许在独立的内存 SQLite 数据库中加载")
        db.create_all()
        db.session.execute(bookitem.__table__.insert(), source)
        apply_batch(batch)
        db.session.commit()
        db.session.execute(text("PRAGMA query_only = ON"))
    reader_page(demo, batch.users, batch.loans, summary)

    # 复用现有查询视图，独立应用不注册登录、写操作、AI 和管理路由。
    for endpoint in ("bookdata", "hotborrowdata", "hotcollectdata", "newbookrecommenddata",
                     "collectdata", "borrowdata", "defaultdata", "userprofile", "userprofilealldata",
                     "usrborrowlistdata", "usrborrowdata", "usrcollectdata"):
        demo.add_url_rule("/" + endpoint, view_func=getattr(views, endpoint), methods=["GET"])

    @demo.get("/api/books/search")
    def search():
        field, query = request.args.get("field", "name"), request.args.get("q", "").strip()
        column = {"name": bookitem.name, "author": bookitem.author, "type": bookitem.type,
                  "isbn": bookitem.isbn, "publisher": bookitem.publish}.get(field)
        if column is None or not 1 <= len(query) <= 100:
            abort(422)
        results = bookitem.query.filter(column.contains(query, autoescape=True)).order_by(bookitem.bid)
        return [dict(key=b.bid, **{k: getattr(b, k) for k in (*BOOK_FIELDS, "price", "intro")})
                for b in results]

    @demo.get("/images/<filename>")
    def cover(filename):
        return send_from_directory(ROOT / "pics", filename, mimetype="image/jpeg")

    @demo.get("/static/<path:filename>")
    def assets(filename):
        mime = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml",
                ".webp": "image/webp", ".json": "application/json", ".png": "image/png",
                ".ico": "image/x-icon", ".jpg": "image/jpeg"}.get(Path(filename).suffix)
        response = send_from_directory(ROOT / "static", filename, mimetype=mime, conditional=False)
        if filename.endswith(".js"):
            # 仅重定向演示响应中的固定 API 前缀，磁盘上的前端构建产物保持原样。
            response.direct_passthrough = False
            script = response.get_data().replace(b"http://127.0.0.1:5000", b"")
            return Response(script, mimetype="application/javascript")
        return response

    @demo.get("/")
    @demo.get("/preview/books")
    @demo.get("/preview/hotRanking")
    def preview():
        html = (ROOT / "templates/index.html").read_text(encoding="utf8")
        bar = render_template("demo_bar.html", summary=summary)
        return html.replace("<body>", "<body>" + bar, 1)

    html_report = (folder / "report.html").read_text(encoding="utf8")

    @demo.get("/demo/report")
    def report():
        return html_report.replace("<main>", '<main><p><a href="/preview/hotRanking">返回热门排行</a>'
                                   '　<a href="/demo/readers">读者记录</a></p>', 1)

    @demo.after_request
    def local_only(response):
        response.headers["Content-Security-Policy"] = "connect-src 'self'; img-src 'self' data: blob:"
        response.headers["Cache-Control"] = "no-store"
        return response

    return demo


def snapshot(demo, target):
    """保留独立查询副本，不覆写已有文件。"""
    from libraryms import db
    target.parent.mkdir(parents=True, exist_ok=True)
    target.touch(exist_ok=False)
    dest = sqlite3.connect(target)
    try:
        with demo.app_context(), db.engine.connect() as conn:
            conn.connection.driver_connection.backup(dest)
    finally:
        dest.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=int, choices=STAGE_NAMES, default=1)
    parser.add_argument("--port", type=int, help="默认第一阶段 5001，第二阶段 5002")
    parser.add_argument("--snapshot", type=Path, help="可选，导出一份新的 SQLite 副本")
    args = parser.parse_args()
    port = args.port or 5000 + args.stage
    app = create_app(OUTPUT_ROOT / f"stage{args.stage}", expected_stage=args.stage)
    if args.snapshot:
        snapshot(app, args.snapshot)
    print(f"http://127.0.0.1:{port}/preview/hotRanking", flush=True)
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=False)


if __name__ == "__main__":
    main()

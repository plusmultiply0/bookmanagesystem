import os
from datetime import date
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from flask import Flask
from flask_jwt_extended import JWTManager
from PIL import Image


class ManagementTests(TestCase):
    def setUp(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import app, db, models, views
            from libraryms.account_access import authorize_account, private_response
            from libraryms.account_security import AccountSecurity
        test = Flask(__name__)
        test.config.update(SQLALCHEMY_DATABASE_URI="sqlite://", JWT_SECRET_KEY="test-only")
        db.init_app(test)
        JWTManager(test)
        test.before_request(authorize_account)
        test.after_request(private_response)
        for rule in app.url_map.iter_rules():
            if rule.endpoint != "static":
                test.add_url_rule(rule.rule, view_func=app.view_functions[rule.endpoint], methods=rule.methods)
        ctx = test.app_context()
        ctx.push()
        self.addCleanup(db.engine.dispose)
        self.addCleanup(ctx.pop)
        db.create_all()
        self.db, self.models, self.client = db, models, test.test_client()
        admin = models.adminusr(username="馆员")
        user = models.normalusr(username="读者")
        db.session.add_all([admin, user, models.normalusr(username="新读者"),
                            models.bookitem(isbn="123", name="球状闪电", type="科幻", number=4),
                            models.bookCollect(username="读者", isbn="123"),
                            models.bookBorrowHistory(borrowusr="读者", name="球状闪电", borrowdate="2026-01-01"),
                            models.bookBorrow(borrowusr="读者", name="球状闪电", borrowdate="2026-01-01",
                                              shouldreturndate="2026-02-01", borrownum=0, returnnum=1, ischecking=1)])
        db.session.flush()

        def headers(account, role, uid):
            state = AccountSecurity(role=role, account_id=uid, password_hash="test", version="v1")
            db.session.add(state)
            db.session.flush()
            return {"Authorization": "Bearer " + views.issue_token(account, state)}
        self.admin = headers(admin, "admin", admin.aid)
        self.user = headers(user, "reader", user.nid)
        db.session.commit()

    @patch("libraryms.index_events.request_sync")
    def test_approved_book_edit_and_delete_sync(self, notify):
        app = self.client.application
        app.config["INDEX_AUTO_SYNC"] = True
        row = dict(name="明朝那些事儿2", author="当年明月", isbn="9787213046322",
                   publish="测试出版社", number=3, price="38", intro="历史故事", type="历史", pubdate="2009")

        def post(path, **payload):
            result = self.client.post(path, headers=self.admin, json=payload)
            self.assertEqual(result.status_code, 200, result.data)

        post("/toaddnewbook", **row)
        post("/newbookaction", name=row["name"], action="no")
        post("/toaddnewbook", **row)
        notify.assert_not_called()
        post("/newbookaction", name=row["name"], action="ok")
        notify.assert_called_once_with(app)
        notify.reset_mock()
        row.update(price="30", number=0, pubdate="2010")
        post("/toeditbook", **row)
        notify.assert_not_called()
        row.update(name="明朝那些事儿2（修订版）")
        post("/toeditbook", **row)
        notify.assert_called_once_with(app)
        notify.reset_mock()
        post("/delbook", isbn=row["isbn"])
        notify.assert_called_once_with(app)

    def test_role_required_for_all_management_endpoints(self):
        for path in ["/api/admin/overview", "/api/admin/readers?source=sample", "/api/admin/books", "/api/admin/book?book_id=1",
                     "/api/admin/reader?username=读者", "/newbookdata"]:
            self.assertEqual(self.client.get(path).status_code, 401)
            self.assertEqual(self.client.get(path, headers=self.user).status_code, 403)
        for path in ["/newbookaction", "/delbook", "/toeditbook", "/toaddnewbook", "/toeditusr", "/todelusr"]:
            self.assertEqual(self.client.post(path, json={}, headers=self.user).status_code, 403)

    def test_overview_drilldown_and_no_fabricated_collection_date(self):
        def get(path):
            r = self.client.get("/api/admin/" + path, headers=self.admin)
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.cache_control.no_store)
            return r.json
        stats = get("overview")
        self.assertEqual((stats["readers"], stats["books"], stats["available"]), (2, 1, 4))
        self.assertEqual(stats["counts"]["pending"], 1)
        self.assertEqual(stats["trend"]["2026-01"]["borrow"], 1)
        self.assertEqual(get("readers?status=pending")["items"][0]["username"], "读者")
        self.assertEqual(get("readers?status=never")["total"], 1)
        self.assertEqual(get("readers?tab=loans&q=球状")["total"], 1)
        self.assertEqual(get("readers?tab=saved&q=不存在")["total"], 0)
        reader = get("reader?username=读者")
        self.assertEqual(reader["tags"], [["科幻", 2]])
        self.assertEqual(reader["saved"][0]["date"], "")
        self.assertEqual([e["action"] for e in reader["recent"]], ["借出"])
        self.assertEqual(self.client.get("/api/admin/reader?username=未知", headers=self.admin).status_code, 404)

    def test_mutations_and_pending_protection(self):
        def edit(path, **payload):
            return self.client.post(path, headers=self.admin, json=payload).status_code
        fields = dict(username="新读者", sex="", tel="123", intro="简介")
        self.assertEqual(edit("/toeditusr", **fields, source="sample"), 404)
        self.assertEqual(edit("/toeditusr", **fields), 200)
        self.assertEqual(self.models.usrinfo.query.one().intro, "简介")
        self.assertEqual(edit("/todelusr", username="读者", confirm="读者"), 409)
        self.assertEqual(edit("/todelusr", username="新读者"), 400)
        self.assertEqual(edit("/todelusr", username="新读者", confirm="新读者"), 200)
        self.assertEqual(self.models.normalusr.query.count(), 1)
        self.assertEqual(self.models.bookitem.query.one().number, 4)

    def test_missing_sample_never_falls_back_to_live(self):
        from pathlib import Path
        with patch("libraryms.management.SAMPLE", Path("missing-test-sample")):
            self.assertEqual(self.client.get("/api/admin/overview?source=sample",
                                             headers=self.admin).status_code, 503)
        self.assertEqual(self.client.get("/api/admin/overview?source=unknown", headers=self.admin).status_code, 400)

    def test_same_title_rankings_drill_down_by_id_and_preserve_history(self):
        from libraryms.loan_ledger import LoanRecord
        m, session = self.models, self.db.session
        for i, code in enumerate(("9780306406157", "9780804429573")):
            book = m.bookitem(name="同名书", author="作者", isbn=code, number=3)
            session.add_all([book, m.bookCollect(username="读者", isbn=code)])
            for _ in range(i+1):
                history = m.bookBorrowHistory(name="旧书名", borrowusr="读者", borrowdate="2026-01-01", returndate="2026-01-02")
                session.add(history)
                session.flush()
                session.add(LoanRecord(book_id=book.bid, title="旧书名", history_id=history.id,
                                       due_on=date(2026, 1, 31), returned_on=date(2026, 1, 2)))
        session.commit()

        def get(path):
            return self.client.get("/api/admin/" + path, headers=self.admin).json
        overview = get("overview")
        self.assertEqual([r["count"] for r in overview["hotLoans"] if r["name"] == "同名书"], [2, 1])
        for label, tab in (("hotLoans", "loans"), ("hotSaved", "saved")):
            editions = [r for r in overview[label] if r["name"] == "同名书"]
            self.assertEqual(len(editions), 2)
            for row in editions:
                detail = get(f"readers?tab={tab}&book_id={row['book_id']}")
                self.assertEqual(detail["total"], row["count"])
                self.assertEqual({r["isbn"] for r in detail["items"]}, {row["isbn"]})
        top = overview["hotLoans"][0]
        self.assertEqual(get("book?book_id=" + str(top["book_id"]))["borrowed"], 2)
        result = self.client.post("/delbook", headers=self.admin, json=top)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(get("overview")["borrowed"], overview["borrowed"])
        self.assertEqual([r["count"] for r in get("overview")["hotLoans"] if r["name"] == "同名书"], [1])

    def test_sample_rank_and_detail_are_isbn_scoped(self):
        from libraryms.management import summarize, reader
        rows = [dict(name="同名书", author="作者", isbn=code, type="小说", date="") for code in ("001", "002")]
        data = summarize({"u": dict(reader("u"), saved=rows)}, {"001": 1, "002": 2}, "2026-12-15")
        data["catalog"] = [dict(r, number=1) for r in rows]
        self.assertEqual(len(data["overview"]["hotSaved"]), 2)
        with patch("libraryms.management.dataset", return_value=data):
            reply = self.client.get("/api/admin/readers?source=sample&tab=saved&isbn=002", headers=self.admin)
            self.assertEqual([r["isbn"] for r in reply.json["items"]], ["002"])
            self.assertEqual(self.client.get("/api/admin/book?source=sample&isbn=002", headers=self.admin).json["collected"], 1)
        self.assertEqual(self.client.post("/delbook", headers=self.admin, json=dict(source="sample", isbn="123")).status_code, 403)

    def test_legacy_title_is_bound_before_new_edition_and_rename(self):
        original = self.models.bookitem.query.one().bid
        data = dict(name="球状闪电", isbn="9780306406157", number=3)
        first = self.client.post("/toaddnewbook", headers=self.admin, json=data)
        response = self.client.post("/newbookaction", headers=self.admin,
                                    json=dict(pending_id=first.json["pending_id"], action="ok"))
        self.assertEqual(response.status_code, 200)
        renamed = self.client.post("/toeditbook", headers=self.admin, json=dict(book_id=original, name="球状闪电·初版"))
        self.assertEqual(renamed.status_code, 200)
        overview = self.client.get("/api/admin/overview", headers=self.admin).json
        self.assertEqual([(b["book_id"], b["name"], b["count"]) for b in overview["hotLoans"]],
                         [(original, "球状闪电·初版", 1)])

    def test_filters_and_stale_inventory(self):
        self.db.session.add_all([self.models.bookitem(name="样书", author="科普", type="科学", number=i, isbn=str(i))
                                 for i in range(13)])
        self.db.session.commit()
        def page(query):
            return self.client.get("/api/admin/books?" + query, headers=self.admin).json
        result = page("q=科普&category=科学&sort=few&page=2")
        self.assertEqual((result["total"], result["pages"], len(result["items"])), (13, 2, 3))
        self.assertEqual(page("stock=scarce")["total"], 4)
        self.assertEqual(page("stock=empty")["total"], 1)
        book = page("q=球状")["items"][0]
        self.models.bookitem.query.filter_by(bid=book["book_id"]).update({"number": 2})
        self.db.session.commit()
        for path in ("/toeditbook", "/delbook"):
            self.assertEqual(self.client.post(path, headers=self.admin, json=book).status_code, 409)
        self.assertEqual(page("q=球状")["items"][0]["number"], 2)

    def test_cover_approval_edit_and_operation_log(self):
        from libraryms.catalog_actions import AdminOperationLog, PendingCover
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.client.application.config["CATALOG_PICS"] = directory.name
        photo = Path(directory.name) / "9780306406157.jpg"
        data = dict(name="同名", isbn="0-306-40615-2", type="文学", number="4")

        def post(path, row, color=None):
            if color is None:
                return self.client.post(path, headers=self.admin, json=row)
            image = BytesIO()
            Image.new("RGB", (90, 120), color).save(image, "PNG")
            image.seek(0)
            return self.client.post(path, headers=self.admin, data={"payload": json.dumps(row), "cover": (image, "a.png")})
        for invalid in (dict(isbn="9780306406151"), dict(number=-1), dict(price="NaN"), dict(pubdate="2026-02-29")):
            self.assertEqual(post("/toaddnewbook", dict(data, **invalid)).status_code, 400)
        self.assertEqual(self.client.post("/toaddnewbook", headers=self.admin, data={
            "payload": json.dumps(data), "cover": (BytesIO(b"invalid"), "a.png")}).status_code, 400)
        first = post("/toaddnewbook", data, "red")
        self.assertEqual(first.status_code, 200)
        self.assertFalse(photo.exists())
        self.assertEqual(post("/toaddnewbook", dict(data, isbn="9780306406157")).status_code, 409)
        second = post("/toaddnewbook", dict(data, isbn="9780804429573"))
        self.assertEqual(second.status_code, 200)
        self.assertEqual(post("/newbookaction", dict(name="同名", action="ok")).status_code, 409)
        self.assertEqual(post("/newbookaction", dict(pending_id=second.json["pending_id"], action="no")).status_code, 200)
        approved = post("/newbookaction", dict(pending_id=first.json["pending_id"], action="ok"))
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(PendingCover.query.count(), 0)
        original = photo.read_bytes()
        with Image.open(photo) as image:
            self.assertEqual(image.format, "JPEG")
        edit = dict(book_id=approved.json["book_id"], name="改名")
        self.assertEqual(post("/toeditbook", edit, "blue").status_code, 200)
        self.assertNotEqual(original, photo.read_bytes())
        self.assertEqual(post("/toaddnewbook", data).status_code, 409)
        self.assertEqual(post("/delbook", edit).status_code, 200)
        logs = AdminOperationLog.query.filter_by(result="success").order_by(AdminOperationLog.id).all()
        self.assertEqual(AdminOperationLog.query.filter_by(result="failed").count(), 8)
        self.assertEqual([r.action for r in logs], ["submit", "submit", "reject", "approve", "edit", "delete"])
        self.assertEqual({r.admin_name for r in logs}, {"馆员"})

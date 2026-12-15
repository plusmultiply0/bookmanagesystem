import os
from unittest import TestCase
from unittest.mock import patch

from flask import Flask
from flask_jwt_extended import JWTManager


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
        for path in ["/api/admin/overview", "/api/admin/readers?source=sample",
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

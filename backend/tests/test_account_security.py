"""账户回归只使用独立的内存数据库和测试登录凭证。"""
import os
from unittest import TestCase
from unittest.mock import patch

from flask import Flask
from flask_jwt_extended import JWTManager
from werkzeug.security import check_password_hash

from login_fixture import verified_login


class AccountTests(TestCase):
    def setUp(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import db, views
            from libraryms.account_security import AccountSecurity
            from libraryms.models import normalusr
        app = Flask(__name__)
        app.config.update(SQLALCHEMY_DATABASE_URI="sqlite://", JWT_SECRET_KEY="test-only")
        db.init_app(app)
        JWTManager(app)
        from libraryms.account_access import authorize_account
        from libraryms import app as original
        app.before_request(authorize_account)
        for rule in original.url_map.iter_rules():
            if rule.endpoint != "static":
                app.add_url_rule(rule.rule, view_func=original.view_functions[rule.endpoint], methods=rule.methods)
        context = app.app_context()
        context.push()
        db.create_all()
        self.addCleanup(db.engine.dispose)
        self.addCleanup(context.pop)
        self.db, self.reader, self.security = db, normalusr, AccountSecurity
        self.client = app.test_client()

    def test_register_hash_and_legacy_upgrade(self):
        response = self.client.post("/register", json=dict(
            nickname="书友", password="试读test9", gender="女", phone="13800000000"))
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(self.reader.query.one().password)
        self.assertTrue(check_password_hash(self.security.query.one().password_hash, "试读test9"))
        # 用 SQL 插入旧格式，绕过新账号的 ORM 写入逻辑。
        self.db.session.execute(self.reader.__table__.insert(), [
            dict(username="旧读者", password="以前的密码"), dict(username="模拟", password=None)])
        self.db.session.commit()
        for user in ("旧读者", "模拟"):
            self.assertEqual(verified_login(self.client, username=user, password="错误").status_code, 401)
        self.assertEqual(self.security.query.count(), 1)
        for _ in range(2):
            self.assertEqual(verified_login(self.client, username="旧读者", password="以前的密码").status_code, 200)
        self.assertEqual(self.security.query.count(), 2)
        self.assertIsNone(self.reader.query.filter_by(username="旧读者").one().password)

    def register(self, name="书友"):
        self.client.post("/register", json=dict(nickname=name, password="Secret7!", gender="女", phone="123"))
        response = verified_login(self.client, username=name, password="Secret7!")
        return {"Authorization": "Bearer " + response.get_json()["access_token"]}

    def test_board_requests_use_current_session(self):
        headers = self.register()
        paths = ("/addmbcomment", "/mbcommentlike", "/mbuploadimages", "/settopmbcomment", "/deletembcomment")
        for path in paths:
            self.assertEqual(self.client.post(path).status_code, 401)
        self.assertEqual(self.client.get("/mbcommentdata").status_code, 401)
        self.assertEqual(self.client.delete("/deletembpic/sample.jpg").status_code, 401)
        for path in ("/settopmbcomment", "/deletembcomment"):
            self.assertEqual(self.client.post(path, headers=headers, json={}).status_code, 403)
        item = dict(type="parent", fromId="书友", createTime="1777777777777",
                    content="借阅建议", likeNum=0, settop=0)
        for fields, code in (({"fromId": "其他"}, 403), ({"settop": 1}, 400), ({}, 200)):
            result = self.client.post("/addmbcomment", json={**item, **fields}, headers=headers)
            self.assertEqual(result.status_code, code)
        posts = self.client.get("/mbcommentdata", headers=headers).get_json()
        self.assertEqual([post["content"] for post in posts], ["借阅建议"])
        reply = dict(type="child", fromId="书友", commentId=posts[0]["id"],
                     createTime="1777777777778", content="补充")
        self.assertEqual(self.client.post("/addmbcomment", headers=headers, json=reply).status_code, 200)
        self.security.query.one().version = "rotated-test-version"
        self.db.session.commit()
        self.assertEqual(self.client.get("/mbcommentdata", headers=headers).status_code, 401)
        self.assertEqual(self.client.post("/addmbcomment", headers=headers, json=reply).status_code, 401)

    def test_private_routes_require_matching_identity(self):
        headers = self.register()
        for path in ("/selfdata", "/selfidea", "/userprofilealldata", "/collectdata",
                     "/borrowdata?history=true", "/defaultdata"):
            self.assertEqual(self.client.get(path).status_code, 401)
            self.assertEqual(self.client.get(path, query_string=None if "?" in path else {"username": "其他"},
                                             headers=headers).status_code, 403)
        for path in ("/selfchange", "/addidea", "/delideas", "/pwdchange", "/tocollect",
                     "/toeditusr", "/todelusr"):
            self.assertEqual(self.client.post(path, headers=headers, json={"username":"其他"}).status_code, 403)
        self.assertEqual(self.client.get("/selfdata", headers=headers).get_json()["username"], "书友")

    def test_change_verifies_current_password_and_rotates_session(self):
        headers = self.register()
        change = {"password": "NextSecret8!", "isadmin": "true"}
        self.assertEqual(self.client.post("/pwdchange", json=change, headers=headers).status_code, 400)
        with patch("libraryms.views.login_guard") as guard:
            change["currentPassword"] = "wrong"
            self.assertEqual(self.client.post("/pwdchange", json=change, headers=headers).status_code, 403)
            guard.return_value.failed.assert_called_once()
            change["currentPassword"] = "Secret7!"
            result = self.client.post("/pwdchange", json=change, headers=headers)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.client.get("/selfdata", headers=headers).status_code, 401)
        new_headers = {"Authorization": "Bearer " + result.get_json()["access_token"]}
        self.assertEqual(self.client.get("/selfdata", headers=new_headers).status_code, 200)
        self.assertEqual(verified_login(self.client, username="书友", password="Secret7!").status_code, 401)
        self.assertEqual(verified_login(self.client, username="书友", password="NextSecret8!").status_code, 200)
        self.assertIsNone(self.reader.query.one().password)

    def test_motto_is_owned_and_duplicate_text_is_independent(self):
        headers = self.register()
        other = self.register("乙")
        def post(path, payload, owner=headers):
            return self.client.post(path, json=payload, headers=owner)
        self.assertEqual(post("/addidea", {"text":" "}).status_code, 400)
        first, second = [post("/addidea", {"text":"静读"}).get_json()["id"] for _ in range(2)]
        self.assertEqual(post("/delidea", {"id":first}, other).status_code, 404)
        self.assertEqual(post("/delidea", {}).status_code, 400)
        self.assertEqual(post("/delidea", {"id":first}).status_code, 200)
        rows = self.client.get("/selfidea", headers=headers).get_json()
        self.assertEqual([row["id"] for row in rows], [second])

    def test_avatar_format_size_ownership_and_reset(self):
        from io import BytesIO
        from PIL import Image

        headers = self.register()
        def upload(raw):
            return self.client.post('/selfavatar', headers=headers, data={"avatar": (raw, "photo.jpg")})
        self.assertEqual(upload(BytesIO(b"invalid")).status_code, 400)
        self.assertEqual(upload(BytesIO(b"x" * 524288)).status_code, 413)
        photo = BytesIO()
        Image.new("RGB", (256, 256), "#184d36").save(photo, format="PNG")
        photo.seek(0)
        result = upload(photo)
        self.assertEqual(result.status_code, 200)
        url = result.get_json()["avatar"]
        self.assertTrue(url.startswith("data:image/jpeg;base64,"))
        self.assertEqual(self.client.get("/selfdata", headers=headers).get_json()["avatar"], url)
        other = self.register("另一位读者")
        self.assertIsNone(self.client.get("/selfdata", headers=other).get_json()["avatar"])
        self.client.post("/selfavatar", headers=headers, json={"reset": True})
        self.assertIsNone(self.client.get("/selfdata", headers=headers).get_json()["avatar"])

    def test_existing_collection_has_no_guessed_date(self):
        from libraryms.models import bookCollect, bookitem
        from libraryms.collection_date import CollectionDate
        headers = self.register()
        self.db.session.add_all([bookitem(name="藏书", isbn="123"),
                                 bookCollect(username="书友", isbn="123")])
        self.db.session.commit()
        def saved_on():
            return self.client.get("/collectdata?username=书友", headers=headers).get_json()[0]["savedOn"]
        def toggle(collected):
            result = self.client.post("/tocollect", headers=headers, json={
                "username": "书友", "isbn": "123", "isCollect": collected})
            self.assertEqual(result.status_code, 200)
        self.assertIsNone(saved_on())
        toggle(True)
        toggle(False)
        self.assertRegex(saved_on(), r"^\d{4}-\d{2}-\d{2}$")
        toggle(True)
        self.assertEqual(CollectionDate.query.count(), 0)

    def test_batch_collection_removal_is_atomic_and_scoped(self):
        from libraryms.models import bookCollect
        from libraryms.collection_date import new_collection
        headers = self.register()
        self.db.session.add_all([new_collection("书友", "123"), new_collection("书友", "456"),
                                 new_collection("其他人", "123")])
        self.db.session.commit()

        def remove(values, user="书友"):
            return self.client.post("/tocollect", headers=headers, json={
                "username": user, "isbns": values, "isCollect": True})

        self.assertEqual(remove(["123"], "其他人").status_code, 403)
        self.assertEqual(remove([]).status_code, 400)
        self.assertEqual(remove(["123", None]).status_code, 400)
        self.assertEqual(remove(["123", "789"]).status_code, 409)
        self.assertEqual(bookCollect.query.count(), 3)
        self.assertEqual(remove(["123", "456", "123"]).get_json()["removed"], 2)
        self.assertEqual(bookCollect.query.one().username, "其他人")

    def test_undo_collection_preserves_dates_and_session(self):
        from datetime import date
        from libraryms.collection_date import CollectionDate
        from libraryms.models import bookCollect, bookitem
        headers = self.register()
        other = self.register("其他人")
        old = bookCollect(username="书友", isbn="123")
        old.date_record = CollectionDate(saved_on=date(2021, 6, 28))
        self.db.session.add_all([old, bookCollect(username="书友", isbn="456"),
                                 bookitem(name="春", isbn="123"), bookitem(name="雨", isbn="456")])
        self.db.session.commit()

        def change(**data):
            return self.client.post("/tocollect", headers=headers, json={"username": "书友", **data})

        token = change(isCollect=True, isbns=["123", "456"]).get_json()["undoToken"]
        self.assertEqual(bookCollect.query.count(), 0)
        self.assertEqual(self.client.post("/tocollect", headers=other, json={
            "username": "其他人", "undoToken": token}).status_code, 403)
        self.assertEqual(change(undoToken=token + "x").status_code, 410)
        with patch("itsdangerous.timed.TimestampSigner.get_timestamp", return_value=9999999999):
            self.assertEqual(change(undoToken=token).status_code, 410)
        self.assertEqual(bookCollect.query.count(), 0)
        self.assertEqual(change(undoToken=token).get_json()["restored"], {"123": "2021-06-28", "456": None})
        self.assertEqual(change(undoToken=token).status_code, 409)
        self.assertEqual(CollectionDate.query.one().saved_on, date(2021, 6, 28))
        self.assertEqual(bookCollect.query.count(), 2)
        single = change(isCollect=True, isbn="123").get_json()["undoToken"]
        self.assertEqual(change(undoToken=single).status_code, 200)
        self.assertEqual(CollectionDate.query.one().saved_on, date(2021, 6, 28))

    def test_reader_loan_cards_and_return_review(self):
        from libraryms.models import bookitem, bookBorrow, bookBorrowHistory
        headers = self.register()
        loan = bookBorrow(name="春", borrowusr="书友", borrownum=2, returnnum=0, ischecking=0)
        self.db.session.add_all([loan, bookitem(name="春", isbn="123", author="林秋"),
                                 bookitem(name="重名", isbn="111"), bookitem(name="重名", isbn="222"),
                                 bookBorrowHistory(name="重名", borrowusr="书友"),
                                 bookBorrowHistory(name="已下架", borrowusr="书友"),
                                 bookBorrow(name="春", borrowusr="其他人", borrownum=1, returnnum=0)])
        self.db.session.commit()
        rows = self.client.get("/borrowdata?username=书友&history=false", headers=headers).get_json()
        self.assertEqual([item["book"]["isbn"] for item in rows], ["123"])
        history = self.client.get("/borrowdata?username=书友&history=true", headers=headers).get_json()
        self.assertEqual([item["book"] for item in history], [None, None])
        request = dict(name="春", borrowusr="书友", id=loan.id, expectedCount=2, expectedPending=0)
        result = self.client.post("/beforetoreturn", headers=headers, json=request)
        self.assertEqual(result.get_json()["borrownum"], 1)
        self.assertEqual(self.client.post("/beforetoreturn", headers=headers, json=request).status_code, 409)
        self.db.session.refresh(loan)
        self.assertEqual((loan.borrownum, loan.returnnum, loan.ischecking), (1, 1, 1))
        self.assertEqual(bookBorrow.query.filter_by(borrowusr="其他人").one().borrownum, 1)

    def test_simulation_marks_only_one_selected_fee(self):
        from libraryms.models import bookitem, bookDefaultRecord
        headers = self.register()
        self.db.session.add(bookitem(name="春", isbn="123"))
        self.db.session.add_all([bookDefaultRecord(name="春", borrowusr=user, ispayfine=0, number=1,
                                                  borrowtimestamp="1600000000000", isreturnbook=0)
                                 for user in ("书友", "书友", "其他人")])
        self.db.session.commit()
        rows = self.client.get("/defaultdata?username=书友", headers=headers).get_json()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["book"]["isbn"], "123")
        data = {"username": "书友", "name": "春", "id": rows[0]["id"]}
        self.assertEqual(self.client.post("/defaultpay", headers=headers, json=data).status_code, 200)
        self.assertEqual(self.client.post("/defaultpay", headers=headers, json=data).status_code, 409)
        other = bookDefaultRecord.query.filter_by(borrowusr="其他人").one()
        self.assertEqual(self.client.post("/defaultpay", headers=headers, json={**data, "id": other.id}).status_code, 409)
        self.assertEqual(bookDefaultRecord.query.filter_by(ispayfine=1).one().id, data["id"])

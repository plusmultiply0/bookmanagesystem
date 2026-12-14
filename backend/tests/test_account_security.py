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
        for path, handler in [("/login", views.login), ("/register", views.register)]:
            app.add_url_rule(path, view_func=handler, methods=["POST"])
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

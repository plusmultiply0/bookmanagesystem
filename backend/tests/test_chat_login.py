import os
from unittest import TestCase
from unittest.mock import patch

from flask import Flask
from flask_jwt_extended import JWTManager, decode_token
from login_fixture import verified_login


class LoginTests(TestCase):
    def test_login_issues_claims_from_database_even_if_payload_claims_differ(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import db
            from libraryms.models import normalusr, adminusr
            from libraryms.views import login

        app = Flask(__name__)
        app.config.update(SQLALCHEMY_DATABASE_URI="sqlite://", JWT_SECRET_KEY="test-only")
        db.init_app(app)
        JWTManager(app)
        app.add_url_rule("/login", view_func=login, methods=["POST"])
        with app.app_context():
            db.create_all()
            db.session.add_all([normalusr(nid=3, username="name", password="user"),
                                adminusr(aid=6, username="name", password="admin")])
            db.session.commit()
            for admin, password, role, uid in [(False, "user", "reader", 3), (True, "admin", "admin", 6)]:
                result = verified_login(app.test_client(), isAdmin=admin, password=password,
                                        username="name", account_role="admin", account_id=999)
                self.assertEqual(result.status_code, 200)
                claims = decode_token(result.get_json()["access_token"])
                self.assertEqual((claims["account_role"], claims["account_id"]), (role, uid))

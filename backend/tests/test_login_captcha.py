import os
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch

from flask import Flask
from flask_jwt_extended import JWTManager

from services.login_guard import CHALLENGE_TTL, TICKET_TTL, LoginGuard
from services.redis_backend import RedisBackend, RedisConfig, RedisUnavailable


class CaptchaTests(TestCase):
    def setUp(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import db
            from libraryms.models import normalusr
            from libraryms.views import login, login_captcha, verify_captcha

        app = Flask(__name__)
        app.config.update(SQLALCHEMY_DATABASE_URI="sqlite://", JWT_SECRET_KEY="test-only")
        db.init_app(app)
        JWTManager(app)
        for path, view in [("/login", login), ("/login/captcha", login_captcha),
                           ("/login/captcha/verify", verify_captcha)]:
            app.add_url_rule(path, view_func=view, methods=["POST"])
        with app.app_context():
            db.create_all()
            db.session.add(normalusr(nid=2, username="reader", password="fixture"))
            db.session.commit()
            self.addCleanup(db.engine.dispose)
        self.client = app.test_client()
        self.guard = LoginGuard(RedisBackend(RedisConfig()))
        self.enter_patch("libraryms.views.login_guard", return_value=self.guard)
        self.entropy = self.enter_patch("services.puzzle_image.secrets")
        self.entropy.choice.side_effect = lambda options: options[0]
        self.entropy.randbelow.return_value = 100
        self.subject = ("reader", False)

    def enter_patch(self, *args, **kwargs):
        mock = patch(*args, **kwargs)
        self.addCleanup(mock.stop)
        return mock.start()

    def post(self, suffix="", **kwargs):
        return self.client.post("/login" + suffix, json={"username": "reader", **kwargs})

    def ticket(self):
        challenge = self.guard.issue(self.subject, 290)
        return self.guard.verify(self.subject, challenge, 290)

    def test_issue_refresh_verify_login_and_replay(self):
        result = self.post("/captcha")
        self.assertEqual(result.headers["Cache-Control"], "no-store")
        puzzle = result.get_json()
        self.assertNotIn("x", puzzle)
        self.assertTrue(puzzle["background"].startswith("data:image/jpeg;base64,"))
        self.assertTrue(puzzle["piece"].startswith("data:image/png;base64,"))
        other = self.post("/captcha", previous=puzzle["scene"]).get_json()
        self.assertNotEqual(puzzle["scene"], other["scene"])
        args = dict(challengeId=puzzle["challengeId"], x=295)
        ticket = self.post("/captcha/verify", **args).get_json()["captchaToken"]
        self.assertEqual(self.post("/captcha/verify", **args).status_code, 410)
        self.assertIn("access_token", self.post(password="fixture", captchaToken=ticket).get_json())
        self.assertEqual(self.post(password="fixture", captchaToken=ticket).status_code, 403)
        self.assertEqual(self.post(password="fixture").status_code, 403)

    def test_wrong_position_invalid_input_and_changed_identity(self):
        challenge = self.guard.issue(self.subject, 290)
        for x, status in [(True, 400), ("290", 400), (10, 422), (290, 410)]:
            self.assertEqual(self.post("/captcha/verify", challengeId=challenge, x=x).status_code, status)
        for changed in [{"username": "other"}, {"isAdmin": True}]:
            token = self.ticket()
            self.assertEqual(self.post(captchaToken=token, **changed).status_code, 403)
            self.assertEqual(self.post(captchaToken=token).status_code, 403)
        self.assertEqual(self.post("/captcha", isAdmin="false").status_code, 400)
        self.assertEqual(self.post(password="wrong", captchaToken=self.ticket()).get_json()["remaining"], 2)

    def test_challenge_ticket_expiry_and_concurrent_use(self):
        with patch("services.login_guard.monotonic", return_value=1) as clock:
            challenge = self.guard.issue(self.subject, 290)
            ticket = self.ticket()
            clock.return_value += TICKET_TTL
            self.assertFalse(self.guard.consume(self.subject, ticket))
            clock.return_value += CHALLENGE_TTL
            self.assertIsNone(self.guard.verify(self.subject, challenge, 290))
        token = self.ticket()
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(lambda _: self.guard.consume(self.subject, token), range(4))), 1)

    def test_limit_cooldown_and_recovery(self):
        with patch("services.login_guard.monotonic", return_value=1) as clock:
            for status in [401, 401, 429]:
                result = self.post(captchaToken=self.ticket(), password="wrong")
                self.assertEqual(result.status_code, status)
            self.assertEqual(result.headers["Retry-After"], "30")
            self.assertEqual(self.post("/captcha").status_code, 429)
            self.assertEqual(self.post("/captcha", isAdmin=True).status_code, 200)
            clock.return_value += 30
            self.assertEqual(self.post(captchaToken=self.ticket(), password="fixture").status_code, 200)
            for _ in range(30):
                self.post("/captcha/verify")
                self.post("/captcha/verify")
            self.assertEqual(self.post("/captcha/verify").get_json()["kind"], "rate")

    def test_redis_outage_does_not_skip_verification(self):
        with (patch.object(self.guard.backend, "enabled", True),
              patch.object(self.guard.backend, "call", side_effect=RedisUnavailable)):
            self.assertEqual(self.post("/captcha").status_code, 503)
            self.assertEqual(self.post(password="fixture").status_code, 503)

"""为独立的 Flask 测试应用生成本地一次性凭证，避免读写开发 Redis。"""

from unittest.mock import patch

from services.login_guard import LoginGuard
from services.redis_backend import RedisBackend, RedisConfig


def verified_login(client, **payload):
    guard = LoginGuard(RedisBackend(RedisConfig()))
    subject = (payload["username"], payload.get("isAdmin", False))
    challenge = guard.issue(subject, 320)
    ticket = guard.verify(subject, challenge, 320)
    with patch("libraryms.views.login_guard", return_value=guard):
        return client.post("/login", json={**payload, "captchaToken": ticket})

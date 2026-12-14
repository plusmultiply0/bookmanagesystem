"""登录验证使用短期、一次性状态。启用 Redis 后不混用进程内状态。"""

from functools import lru_cache
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

from services.redis_backend import RedisUnavailable, get_redis


CHALLENGE_TTL = 120
TICKET_TTL = 30
TOLERANCE = 12  # 800 像素原图坐标系


class LoginGuard:
    def __init__(self, backend):
        self.backend = backend
        self._local = {}
        self._lock = Lock()

    def _save(self, key, value, ttl):
        if self.backend.invalid:
            raise RedisUnavailable()
        if self.backend.enabled:
            self.backend.call("set", key, value, ex=ttl)
            return
        with self._lock:
            now = monotonic()
            if len(self._local) >= 10000:
                self._local = {k: v for k, v in self._local.items() if v[1] > now}
                if len(self._local) >= 10000:
                    raise RedisUnavailable()
            self._local[key] = (value, now + ttl)

    def _take(self, key):
        if self.backend.invalid:
            raise RedisUnavailable()
        if self.backend.enabled:
            return self.backend.call("getdel", key)
        with self._lock:
            value, deadline = self._local.pop(key, (None, 0))
            return value if deadline > monotonic() else None

    def issue(self, subject, x):
        challenge = token_urlsafe(32)
        key = self.backend.key("login:challenge", challenge)
        self._save(key, self.backend.key("subject", *subject) + "|" + str(x), CHALLENGE_TTL)
        return challenge

    def verify(self, subject, challenge, x):
        # 先原子取走题目。答错、身份变更或并发提交均不能重用原题。
        value = self._take(self.backend.key("login:challenge", challenge))
        if value is None:
            return None
        owner, answer = value.rsplit("|", 1)
        if owner != self.backend.key("subject", *subject):
            return None
        if abs(x - int(answer)) > TOLERANCE:
            raise Misaligned()
        ticket = token_urlsafe(32)
        self._save(self.backend.key("login:ticket", ticket), owner, TICKET_TTL)
        return ticket

    def consume(self, subject, ticket):
        if not isinstance(ticket, str) or len(ticket) != 43:
            return False
        owner = self._take(self.backend.key("login:ticket", ticket))
        return owner == self.backend.key("subject", *subject)


class Misaligned(Exception):
    pass


@lru_cache(maxsize=1)
def login_guard():
    return LoginGuard(get_redis())

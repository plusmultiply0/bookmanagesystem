"""登录验证使用短期、一次性状态。启用 Redis 后不混用进程内状态。"""

from functools import lru_cache
from math import ceil
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

from services.redis_backend import RedisUnavailable, get_redis


CHALLENGE_TTL = 120
TICKET_TTL = 30
TOLERANCE = 12  # 800 像素原图坐标系
MAX_FAILURES = 3
LOCK_SECONDS = 30
FAILURE_WINDOW = 300

# 地址配额按固定窗口计数。账号密码第三次失败时，从该次请求重新计算冷却时间。
_COUNT = """
local count = tonumber(redis.call('GET', KEYS[1]) or '0')
if ARGV[1] == '1' then
    count = redis.call('INCR', KEYS[1])
    if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[2]) end
    if count == tonumber(ARGV[3]) then redis.call('EXPIRE', KEYS[1], ARGV[4]) end
end
return {count, redis.call('TTL', KEYS[1])}
"""


class LoginLimited(Exception):
    def __init__(self, kind, wait):
        self.kind = kind
        self.wait = max(1, wait)


class LoginGuard:
    def __init__(self, backend):
        self.backend = backend
        self._local = {}
        self._lock = Lock()

    def _store_local(self, key, value, deadline):
        if key not in self._local and len(self._local) >= 10000:
            now = monotonic()
            self._local = {k: v for k, v in self._local.items() if v[1] > now}
            if len(self._local) >= 10000:
                raise RedisUnavailable()
        self._local[key] = (value, deadline)

    def _save(self, key, value, ttl):
        if self.backend.invalid:
            raise RedisUnavailable()
        if self.backend.enabled:
            self.backend.call("set", key, value, ex=ttl)
            return
        with self._lock:
            self._store_local(key, value, monotonic() + ttl)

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

    def _count(self, key, ttl, *, increment=True, lock_at=0):
        if self.backend.invalid:
            raise RedisUnavailable()
        if self.backend.enabled:
            return self.backend.call("eval", _COUNT, 1, key, int(increment), ttl, lock_at, LOCK_SECONDS)
        with self._lock:
            now = monotonic()
            count, deadline = self._local.get(key, (0, 0))
            if now >= deadline:
                count, deadline = 0, now + ttl
            if increment:
                count += 1
                if count == lock_at:
                    deadline = now + LOCK_SECONDS
                self._store_local(key, count, deadline)
            return count, ceil(deadline - now)

    def _failure_key(self, address, subject):
        username, admin = subject
        return self.backend.key("login:failures", address, username.strip().casefold(), admin)

    def check(self, address, endpoint, subject):
        count, wait = self._count(self.backend.key("login:requests", address, endpoint), 60)
        if count > (30 if endpoint == "login_captcha" else 60):
            raise LoginLimited("rate", wait)
        failed, wait = self._count(self._failure_key(address, subject), FAILURE_WINDOW, increment=False)
        if failed >= MAX_FAILURES:
            raise LoginLimited("credentials", wait)

    def failed(self, address, subject):
        failed, wait = self._count(self._failure_key(address, subject), FAILURE_WINDOW, lock_at=MAX_FAILURES)
        if failed >= MAX_FAILURES:
            raise LoginLimited("credentials", wait)
        return MAX_FAILURES - failed

    def succeeded(self, address, subject):
        self._take(self._failure_key(address, subject))


class Misaligned(Exception):
    pass


@lru_cache(maxsize=1)
def login_guard():
    return LoginGuard(get_redis())

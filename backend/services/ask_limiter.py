"""单轮和 SSE 共用滑动窗口与并发名额。Redis 不可用时使用进程内配额。"""

from collections import deque
from contextlib import contextmanager
from math import ceil
from threading import Lock
from time import monotonic
from uuid import uuid4

from services.redis_backend import RedisUnavailable
from services.redis_lease import renewing


_NOW = """
local time = redis.call('TIME')
local now = time[1] * 1000 + math.floor(time[2] / 1000)
"""
_ACQUIRE = _NOW + """
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - 60000)
redis.call('ZREMRANGEBYSCORE', KEYS[2], '-inf', now)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    return math.ceil((oldest[2] + 60000 - now) / 1000)
end
if redis.call('ZCARD', KEYS[2]) >= tonumber(ARGV[2]) then return 2 end
redis.call('ZADD', KEYS[1], now, ARGV[3])
redis.call('EXPIRE', KEYS[1], 60)
redis.call('ZADD', KEYS[2], now + ARGV[4] * 1000, ARGV[3])
redis.call('EXPIRE', KEYS[2], ARGV[4])
return 0
"""
_RENEW = _NOW + """
local deadline = redis.call('ZSCORE', KEYS[1], ARGV[1])
if not deadline or tonumber(deadline) <= now then return 0 end
redis.call('ZADD', KEYS[1], now + ARGV[2] * 1000, ARGV[1])
return redis.call('EXPIRE', KEYS[1], ARGV[2])
"""


class AskBusy(Exception):
    def __init__(self, retry_after: int):
        self.retry_after = retry_after
        super().__init__("问答请求过多")


class AskLimiter:
    def __init__(self, per_minute: int = 10, concurrency: int = 2, backend=None):
        self.backend = backend if backend and backend.enabled else None
        self.per_minute = per_minute
        self.concurrency = concurrency
        self._lock = Lock()
        self._active = 0
        self._requests = deque()

    @contextmanager
    def slot(self, client: str):
        db = self.backend
        if db:
            active, token, ttl = db.key("active"), uuid4().hex, db.config.redis_lease_ttl
            try:
                delay = db.call("eval", _ACQUIRE, 2, db.key("requests", client), active,
                                self.per_minute, self.concurrency, token, ttl)
            except RedisUnavailable:
                pass
            else:
                if delay:
                    raise AskBusy(delay)
                with renewing(ttl, lambda: db.call("eval", _RENEW, 1, active, token, ttl),
                              lambda: db.call("zrem", active, token)):
                    yield
                return
        with self._local(client):
            yield

    @contextmanager
    def _local(self, client):
        with self._lock:
            now = monotonic()
            while self._requests and self._requests[0][0] <= now - 60:
                self._requests.popleft()
            previous = [t for t, host in self._requests if host == client]
            if len(previous) >= self.per_minute:
                raise AskBusy(max(1, ceil(previous[0] + 60 - now)))
            if self._active >= self.concurrency:
                raise AskBusy(2)
            self._requests.append((now, client))
            self._active += 1
        try:
            yield
        finally:
            with self._lock:
                self._active -= 1

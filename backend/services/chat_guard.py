"""会话写入独占，同账号不同会话可以并行。清空历史时对该账号独占。"""

from contextlib import contextmanager
from uuid import uuid4

from services.conversation_service import ConversationError
from services.redis_backend import RedisUnavailable
from services.redis_lease import renewing

# KEYS 分别为会话锁（或清空锁）、账号清空锁、账号活跃租约集合。
_GUARD = """
local time = redis.call('TIME')
local now = time[1] * 1000 + math.floor(time[2] / 1000)
local token, ttl, op = ARGV[1], tonumber(ARGV[2]), ARGV[3]
local clear = ARGV[4] == '1'
if op == 'acquire' then
    redis.call('ZREMRANGEBYSCORE', KEYS[3], '-inf', now)
    if redis.call('EXISTS', KEYS[2]) == 1 then return 0 end
    if clear and redis.call('ZCARD', KEYS[3]) > 0 then return 0 end
    if not redis.call('SET', KEYS[1], token, 'NX', 'EX', ttl) then return 0 end
elseif op == 'release' then
    redis.call('ZREM', KEYS[3], token)
    if redis.call('GET', KEYS[1]) == token then return redis.call('DEL', KEYS[1]) end
    return 0
elseif redis.call('GET', KEYS[1]) ~= token then
    return 0
else
    redis.call('EXPIRE', KEYS[1], ttl)
end
if not clear then
    redis.call('ZADD', KEYS[3], now + ttl * 1000, token)
    redis.call('EXPIRE', KEYS[3], ttl)
end
return 1
"""


@contextmanager
def chat_guard(db, owner, key, *, clear=False):
    if db is None:
        yield None
        return
    barrier = db.key("chat-clear", owner)
    lock = barrier if clear else db.key("chat-lock", owner, key)
    active = db.key("chat-busy", owner)
    ttl, token = db.config.redis_lease_ttl, uuid4().hex

    def action(op):
        return db.call("eval", _GUARD, 3, lock, barrier, active, token, ttl, op, int(clear))

    try:
        acquired = action("acquire")
    except RedisUnavailable:
        # 获取前不可用时仍有进程内互斥和数据库版本校验。
        yield None
        return
    if not acquired:
        raise ConversationError(409, "会话正在更新，请稍后重试")
    with renewing(ttl, lambda: action("renew"), lambda: action("release")) as lost:
        def verify():
            try:
                if not lost.is_set() and action("renew"):
                    return
            except RedisUnavailable:
                raise ConversationError(503, "暂时无法确认会话锁，请重试") from None
            raise ConversationError(409, "本轮会话锁已过期，请重新打开对话")

        yield verify

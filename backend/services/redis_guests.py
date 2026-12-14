"""访客会话使用带过期时间的 JSON。读写时刷新全局最近访问顺序。"""

from contextlib import contextmanager
from secrets import token_urlsafe

from schemas.conversation import History
from services.conversation_service import ConversationError
from services.redis_backend import RedisUnavailable


# 原子比较上一版内容，过期、删除或已被替换时拒绝迟到的提交。
_SESSION = """
local old = redis.call('GET', KEYS[1])
if ARGV[1] == 'delete' then
    redis.call('ZREM', KEYS[2], KEYS[1])
    return redis.call('DEL', KEYS[1])
end
if ARGV[1] == 'write' then
    if (old or '') ~= ARGV[5] then return 0 end
    redis.call('SET', KEYS[1], ARGV[6], 'EX', ARGV[2])
elseif not old then
    return false
else
    redis.call('EXPIRE', KEYS[1], ARGV[2])
end
local now = redis.call('TIME')
local score = now[1] * 1000000 + now[2]
redis.call('ZREMRANGEBYSCORE', KEYS[2], '-inf', score - ARGV[2] * 1000000)
redis.call('ZADD', KEYS[2], score, KEYS[1])
redis.call('EXPIRE', KEYS[2], ARGV[2])
local excess = redis.call('ZCARD', KEYS[2]) - tonumber(ARGV[3])
if excess > 0 then
    local removed = redis.call('ZPOPMIN', KEYS[2], excess)
    for i = 1, #removed, 2 do
        if string.sub(removed[i], 1, #ARGV[4]) == ARGV[4] then redis.call('DEL', removed[i]) end
    end
end
if ARGV[1] == 'write' then return 1 end
return old
"""


class RedisGuests:
    def __init__(self, backend, config):
        self.db = backend
        self.config = config

    def _apply(self, owner, key, op, *args):
        try:
            result = self.db.call("eval", _SESSION, 2, self.db.key("guest", owner, key),
                                  self.db.key("guest-lru"), op, self.db.config.redis_session_ttl,
                                  self.config.chat_max_sessions, self.db.key("guest") + ":", *args)
        except RedisUnavailable:
            raise ConversationError(503, "访客会话暂时不可用，请稍后重试") from None
        if not result:
            if op == "write":
                raise ConversationError(409, "会话已更新或过期，请重新打开")
            raise ConversationError(404, "会话不存在或已过期")
        return result

    def _read(self, owner, key):
        raw = self._apply(owner, key, "read")
        try:
            page = History.model_validate_json(raw)
            if page.conversation_id != key:
                raise ValueError
        except ValueError:
            raise ConversationError(503, "会话数据不可用，请新建对话") from None
        return raw, page

    def history(self, owner, key):
        return self._read(owner, key)[1]

    def delete(self, owner, key):
        self._apply(owner, key, "delete")

    @contextmanager
    def reserve(self, owner, request):
        key = request.conversation_id or "r." + token_urlsafe(24)
        old, turns = "", []
        if request.conversation_id:
            old, page = self._read(owner, key)
            turns = page.turns
        if request.regenerate_id:
            if (not turns or turns[-1].request_id != request.regenerate_id
                    or turns[-1].question != request.question):
                raise ConversationError(409, "仅支持重新生成最后一轮")
            turns = turns[:-1]

        def save(turn):
            complete = History(conversation_id=key, turns=[*turns, turn][-self.config.chat_max_rounds:])
            self._apply(owner, key, "write", old, complete.model_dump_json())

        yield History(conversation_id=key, turns=turns), save

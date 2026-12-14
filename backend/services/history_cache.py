"""缓存近期问答页。数据库仍决定所有权、过期时间、版本和分页边界。"""

from schemas.conversation import ConversationPage
from services.redis_backend import RedisUnavailable


_PUT = """
redis.call('HSET', KEYS[1], ARGV[1], ARGV[2])
redis.call('HEXPIRE', KEYS[1], ARGV[3], 'FIELDS', 1, ARGV[1])
return 1
"""


class HistoryCache:
    def __init__(self, backend, repository, config):
        self.db = backend
        self.repo = repository
        self.limits = {config.chat_history_page_size, config.chat_max_rounds, config.chat_max_rounds + 1}

    def _account(self, owner):
        return self.db.key("history", owner.role, owner.user_id)

    def _field(self, key, limit):
        return self.db.key("page", key, limit)

    def invalidate(self, owner, key=None):
        name = self._account(owner)
        try:
            if key is None:
                self.db.call("unlink", name)
            else:
                self.db.call("hdel", name, *(self._field(key, n) for n in self.limits))
        except RedisUnavailable:
            pass  # 已提交的 MySQL 事务不能因缓存异常而被报告为失败。

    def read(self, owner, key, limit, before=None):
        if before is not None or limit not in self.limits:
            return self.repo.history(owner, key, limit, before)
        name, field = self._account(owner), self._field(key, limit)
        try:
            raw = self.db.call("hget", name, field)
            if raw:
                page = ConversationPage.model_validate_json(raw)
                if (page.conversation_id == key and len(page.turns) <= limit
                        and self.repo.history_version(owner, key) == page.version):
                    return page
        except (RedisUnavailable, ValueError):
            pass
        page = self.repo.history(owner, key, limit)
        try:
            self.db.call("eval", _PUT, 1, name, field, page.model_dump_json(), self.db.config.redis_cache_ttl)
        except RedisUnavailable:
            pass
        return page

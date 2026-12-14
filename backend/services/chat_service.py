"""会话路由、跨进程写锁和数据库版本校验。"""

from contextlib import contextmanager
from threading import Lock
from uuid import uuid4

from schemas.conversation import ChatRequest, History
from services.conversation_service import Account, ConversationError, ConversationStore
from services.rag_config import ChatConfig
from services.redis_guests import RedisGuests
from services.history_cache import HistoryCache
from services.chat_guard import chat_guard


class ChatService:
    def __init__(self, config: ChatConfig, repository=None, backend=None):
        self.config = config
        self.memory = ConversationStore(config)
        self.backend = backend if backend and backend.enabled else None
        self.guests = RedisGuests(self.backend, config) if self.backend else None
        if repository is None:
            from services.chat_repository import ChatRepository
            repository = ChatRepository(config)
        self.repository = repository
        self.cache = HistoryCache(self.backend, repository, config) if self.backend else None
        self._busy = set()
        self._lock = Lock()

    def persistent(self, owner):
        return isinstance(owner, Account) and self.config.chat_persistence_enabled

    def _temporary(self, owner, key):
        if isinstance(owner, str):
            if key and key.startswith("r."):
                # 已共享的会话不可在故障时写出另一条本地历史。
                if not self.guests:
                    raise ConversationError(503, "访客会话暂时不可用，请稍后重试")
                return self.guests
            if not key and self.guests and not self.backend.cooling_down:
                return self.guests
        return self.memory

    def managed(self, owner):
        if not isinstance(owner, Account):
            raise ConversationError(401, "请登录后管理历史会话")
        if not self.config.chat_persistence_enabled:
            raise ConversationError(503, "history_disabled")
        return self.repository

    def history(self, owner, key, limit=None, before=None):
        if not self.persistent(owner):
            return self._temporary(owner, key).history(owner, key)
        size = limit or self.config.chat_history_page_size
        if self.cache:
            return self.cache.read(owner, key, size, before)
        return self.repository.history(owner, key, size, before)

    def rename(self, owner, key, title):
        result = self.managed(owner).rename(owner, key, title)
        if self.cache:
            self.cache.invalidate(owner, key)
        return result

    def delete(self, owner, key):
        if not self.persistent(owner):
            return self._temporary(owner, key).delete(owner, key)
        self.repository.delete(owner, key)
        if self.cache:
            self.cache.invalidate(owner, key)

    def clear(self, owner):
        repo = self.managed(owner)
        with chat_guard(self.backend, owner, None, clear=True):
            with self._lock:
                if any(user == owner for user, _ in self._busy):
                    raise ConversationError(409, "请等待生成结束后再清空历史")
            count = repo.clear(owner)
        if self.cache:
            self.cache.invalidate(owner)
        return count

    @contextmanager
    def reserve(self, owner, request: ChatRequest):
        key = request.conversation_id or uuid4().hex
        with chat_guard(self.backend, owner, key) as verify:
            with self._reserve(owner, request, key) as (history, commit):
                def guarded_save(turn):
                    if verify:
                        verify()
                    return commit(turn)

                yield history, guarded_save

    @contextmanager
    def _reserve(self, owner, request, key):
        if not self.persistent(owner):
            with self._temporary(owner, request.conversation_id).reserve(owner, request) as reservation:
                yield reservation
            return

        ticket = (owner, key)
        with self._lock:
            if ticket in self._busy:
                raise ConversationError(409, "当前对话正在生成，请稍后重试")
            self._busy.add(ticket)
        try:
            if request.conversation_id:
                limit = self.config.chat_max_rounds + int(bool(request.regenerate_id))
                page = self.history(owner, key, limit)
                version, turns = page.version, page.turns
            else:
                # 第一轮成功后再创建会话，失败和取消不会留下空记录。
                self.repository.check_capacity(owner)
                version, turns = None, []
            if request.conversation_version is not None and request.conversation_version != version:
                raise ConversationError(409, "会话已更新，请重新打开对话")
            if request.regenerate_id:
                if (not turns or turns[-1].request_id != request.regenerate_id
                        or turns[-1].question != request.question):
                    raise ConversationError(409, "仅支持重新生成最后一轮，请刷新对话")
                turns = turns[:-1]

            def save(turn):
                result = self.repository.save(owner, key, version, turn, request.regenerate_id)
                if self.cache:
                    self.cache.invalidate(owner, key)
                return result

            yield History(conversation_id=key, turns=turns), save
        finally:
            with self._lock:
                self._busy.discard(ticket)

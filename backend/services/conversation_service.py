"""单进程会话。只在状态切换时加锁，检索和模型调用不持锁。"""

from contextlib import contextmanager
from dataclasses import dataclass, field
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

from schemas.conversation import ChatRequest, History, Turn
from services.rag_config import ChatConfig


@dataclass(frozen=True)
class Account:
    role: str
    user_id: int


class ConversationError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        super().__init__(detail)


@dataclass
class _Session:
    owner: Account | str
    touched: float
    turns: list[Turn] = field(default_factory=list)
    busy: bool = False


class ConversationStore:
    def __init__(self, config: ChatConfig, clock=monotonic):
        self.config = config
        self._clock = clock
        self._sessions: dict[str, _Session] = {}
        self._lock = Lock()

    def _purge(self, now: float) -> None:
        for key, session in list(self._sessions.items()):
            if not session.busy and now - session.touched >= self.config.chat_session_ttl:
                del self._sessions[key]

    def _lookup(self, owner: Account | str, key: str) -> _Session:
        session = self._sessions.get(key)
        if not session or session.owner != owner:
            raise ConversationError(404, "会话已过期或不存在，请新建对话")
        return session

    def history(self, owner: Account | str, key: str) -> History:
        with self._lock:
            now = self._clock()
            self._purge(now)
            session = self._lookup(owner, key)
            session.touched = now
            return History(conversation_id=key, turns=session.turns)

    def delete(self, owner: Account | str, key: str) -> None:
        with self._lock:
            self._purge(self._clock())
            self._lookup(owner, key)
            # 被删除的会话即使有迟到的生成结果也不会被重新插入。
            del self._sessions[key]

    @contextmanager
    def reserve(self, owner: Account | str, request: ChatRequest):
        with self._lock:
            now = self._clock()
            self._purge(now)
            key = request.conversation_id
            if key:
                session = self._lookup(owner, key)
                if session.busy:
                    raise ConversationError(409, "当前对话正在生成，请稍后重试")
            else:
                if request.regenerate_id:
                    raise ConversationError(409, "请在原会话中重新生成")
                if len(self._sessions) >= self.config.chat_max_sessions:
                    idle = [k for k, s in self._sessions.items() if not s.busy]
                    if not idle:
                        raise ConversationError(429, "会话繁忙，请稍后重试")
                    del self._sessions[min(idle, key=lambda k: self._sessions[k].touched)]
                key = token_urlsafe(24)
                session = self._sessions[key] = _Session(owner, now)
            turns = session.turns
            if request.regenerate_id:
                if (not turns or turns[-1].request_id != request.regenerate_id
                        or turns[-1].question != request.question):
                    raise ConversationError(409, "仅支持重新生成最后一轮，请刷新对话")
                turns = turns[:-1]
            session.busy = True

        def commit(turn: Turn) -> None:
            with self._lock:
                if self._sessions.get(key) is not session or not session.busy:
                    raise ConversationError(409, "会话已关闭")
                session.turns = [*turns, turn][-self.config.chat_max_rounds:]

        try:
            yield History(conversation_id=key, turns=turns), commit
        finally:
            with self._lock:
                session.busy = False
                session.touched = self._clock()
                if not session.turns and self._sessions.get(key) is session:
                    del self._sessions[key]

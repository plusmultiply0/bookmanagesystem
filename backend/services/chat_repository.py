"""账号会话的短事务。每次调用各自创建 Flask 上下文，不跨生成过程持有连接。"""

from contextlib import contextmanager
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError

from libraryms import app as flask_app, db
from libraryms.chat_models import ChatConversation as Conversation, ChatMessage as Message
from libraryms.models import normalusr, adminusr
from schemas.conversation import ConversationList, ConversationPage, ConversationSummary, Turn
from services.conversation_service import Account, ConversationError
from services.rag_config import ChatConfig


DEFAULT_TITLE = "新对话"


def _summary(row):
    return ConversationSummary(conversation_id=row.id, title=row.title, version=row.version,
                               updated_at=row.updated_at.isoformat() + "Z")


def _turn(row):
    return Turn.model_validate(row, from_attributes=True)


def _values(turn):
    values = turn.model_dump(exclude={"sources"})
    # BookResponse 的数据库输入字段名为 bid，公开 API 输出字段名为 key。
    values["sources"] = [{"bid": b.key, **b.model_dump(exclude={"key", "score"})} for b in turn.sources]
    return values


class ChatRepository:
    def __init__(self, config: ChatConfig, app=flask_app, clock=datetime.utcnow):
        self.config = config
        self.app = app
        self.clock = clock

    @contextmanager
    def _session(self, write=False):
        with self.app.app_context():
            try:
                yield
                if write:
                    db.session.commit()
            except SQLAlchemyError:
                db.session.rollback()
                raise ConversationError(503, "会话存储暂时不可用，请稍后重试") from None

    def _cutoff(self):
        return self.clock() - timedelta(days=self.config.chat_history_retention_days)

    def _owned(self, owner: Account):
        return Conversation.query.filter_by(user_role=owner.role, user_id=owner.user_id)

    def _active(self, owner):
        return self._owned(owner).filter(Conversation.updated_at >= self._cutoff())

    def _get(self, owner, key, lock=False):
        query = self._active(owner).filter_by(id=key)
        row = (query.with_for_update() if lock else query).one_or_none()
        if row is None:
            raise ConversationError(404, "会话不存在或已过期")
        return row

    def _lock_account(self, owner):
        # 串行化同一账号的建会话与容量检查，不锁住其他账号。
        column = adminusr.aid if owner.role == "admin" else normalusr.nid
        if db.session.query(column).filter(column == owner.user_id).with_for_update().first() is None:
            raise ConversationError(401, "账号不存在，请重新登录")

    def _title(self, text):
        return " ".join(text.split())[:self.config.chat_title_max_length] or DEFAULT_TITLE

    def check_capacity(self, owner):
        # 新会话在调用模型前先检查，提交时仍在锁内再次核对。
        with self._session():
            self._ensure_capacity(owner)

    def _ensure_capacity(self, owner):
        if self._active(owner).count() >= self.config.chat_max_conversations_per_user:
            raise ConversationError(409, "会话数量已达上限，请先删除不需要的对话")

    def _insert(self, owner, key, title):
        self._lock_account(owner)
        self._ensure_capacity(owner)
        now = self.clock()
        row = Conversation(id=key, user_role=owner.role, user_id=owner.user_id, title=self._title(title),
                           version=0, updated_at=now, created_at=now)
        db.session.add(row)
        db.session.flush()
        return row

    def create(self, owner, title=DEFAULT_TITLE):
        with self._session(write=True):
            return _summary(self._insert(owner, uuid4().hex, title))

    def list_page(self, owner, page, limit):
        with self._session():
            rows = self._active(owner).order_by(Conversation.updated_at.desc(), Conversation.id.desc()) \
                .offset((page - 1) * limit).limit(limit + 1).all()
            return ConversationList(items=[_summary(row) for row in rows[:limit]], page=page,
                                    has_more=len(rows) > limit, title_max_length=self.config.chat_title_max_length)

    def history_version(self, owner, key):
        with self._session():
            version = self._active(owner).filter_by(id=key).with_entities(Conversation.version).scalar()
            if version is None:
                raise ConversationError(404, "会话不存在或已过期")
            return version

    def history(self, owner, key, limit, before=None):
        with self._session():
            row = self._get(owner, key)
            query = Message.query.filter_by(conversation_id=row.id)
            if before is not None:
                query = query.filter(Message.id < before)
            rows = query.order_by(Message.id.desc()).limit(limit + 1).all()
            return ConversationPage(**_summary(row).model_dump(),
                                    turns=[_turn(item) for item in reversed(rows[:limit])],
                                    next_before=rows[limit - 1].id if len(rows) > limit else None)

    def rename(self, owner, key, title):
        if not title.strip() or len(title.strip()) > self.config.chat_title_max_length:
            raise ConversationError(422, "标题为空或过长")
        with self._session(write=True):
            row = self._get(owner, key, lock=True)
            row.title = self._title(title)
            row.updated_at = self.clock()
            row.version += 1
            return _summary(row)

    def save(self, owner, key, version, turn: Turn, regenerate_id=None):
        """version=None 仅用于首次完整回答。旧版本不能覆盖其他请求的结果。"""
        with self._session(write=True):
            if version is None:
                row = self._insert(owner, key, turn.question)
            else:
                row = self._get(owner, key, lock=True)
                if row.version != version:
                    raise ConversationError(409, "会话已更新，请刷新后重试")
            values = _values(turn)
            if regenerate_id:
                last = Message.query.filter_by(conversation_id=key).order_by(Message.id.desc()).first()
                if not last or last.request_id != regenerate_id or last.question != turn.question:
                    raise ConversationError(409, "仅支持重新生成最后一轮")
                for name, value in values.items():
                    setattr(last, name, value)
            else:
                db.session.add(Message(conversation_id=key, created_at=self.clock(), **values))
                if row.version == 0 and row.title == self._title(DEFAULT_TITLE):
                    row.title = self._title(turn.question)
            row.updated_at = self.clock()
            row.version += 1
            return _summary(row)

    @staticmethod
    def _remove(query):
        ids = [row.id for row in query.with_entities(Conversation.id).with_for_update().all()]
        if ids:
            Message.query.filter(Message.conversation_id.in_(ids)).delete(synchronize_session=False)
            Conversation.query.filter(Conversation.id.in_(ids)).delete(synchronize_session=False)
        return len(ids)

    def delete(self, owner, key):
        with self._session(write=True):
            if not self._remove(self._owned(owner).filter_by(id=key)):
                raise ConversationError(404, "会话不存在或已过期")

    def clear(self, owner):
        with self._session(write=True):
            self._lock_account(owner)
            return self._remove(self._owned(owner))

    def prune(self, owner=None):
        with self._session(write=True):
            query = self._owned(owner) if owner else Conversation.query
            return self._remove(query.filter(Conversation.updated_at < self._cutoff()))

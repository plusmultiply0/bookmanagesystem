"""只保存完整问答。时间使用 UTC，账号以角色和对应用户表的主键共同标识。"""

from datetime import datetime

from sqlalchemy.dialects.mysql import MEDIUMTEXT

from libraryms import db


class ChatConversation(db.Model):
    __tablename__ = "chat_conversation"
    __table_args__ = (
        db.Index("ix_chat_owner_updated", "user_role", "user_id", "updated_at", "id"),
        db.Index("ix_chat_expiry", "updated_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_bin"},
    )
    id = db.Column(db.String(64), primary_key=True)
    user_id = db.Column(db.Integer, nullable=False)
    user_role = db.Column(db.String(20), nullable=False)
    title = db.Column(db.String(100), nullable=False)
    version = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class ChatMessage(db.Model):
    __tablename__ = "chat_message"
    __table_args__ = (
        db.Index("ix_chat_turns", "conversation_id", "id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_bin"},
    )
    id = db.Column(db.BigInteger().with_variant(db.Integer(), "sqlite"), primary_key=True)
    conversation_id = db.Column(db.String(64), db.ForeignKey("chat_conversation.id", ondelete="CASCADE"),
                                nullable=False)
    request_id = db.Column(db.String(64), nullable=False, unique=True)
    question = db.Column(db.Text, nullable=False)
    answer = db.Column(db.Text().with_variant(MEDIUMTEXT(), "mysql"), nullable=False)
    sources = db.Column(db.JSON, nullable=False)
    topic = db.Column(db.Text().with_variant(MEDIUMTEXT(), "mysql"), nullable=False)
    reference_ids = db.Column(db.JSON, nullable=False)
    focus_id = db.Column(db.Integer)
    fallback = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


def create_chat_tables():
    db.metadata.create_all(bind=db.engine, tables=[ChatConversation.__table__, ChatMessage.__table__],
                           checkfirst=True)

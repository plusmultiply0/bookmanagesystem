"""在正式馆藏变更的最外层事务提交后通知后台索引任务。"""

from flask import current_app
from sqlalchemy import event, inspect

from embeddings.books import INDEX_FIELDS
from libraryms import db
from libraryms.models import bookitem
from services.index_sync import request_sync


_PENDING = "catalog_index_transactions"


@event.listens_for(db.session.session_factory, "after_flush")
def track_books(session, flush_context):
    if not current_app.config.get("INDEX_AUTO_SYNC"):
        return
    # 离线初始化和批量导入由命令在提交后统一同步，避免命令退出时丢失后台任务。
    if session.info.get("batch_index_sync"):
        return
    changed = any(isinstance(row, bookitem) for rows in (session.new, session.deleted) for row in rows)
    if not changed:
        changed = any(isinstance(row, bookitem) and any(
            inspect(row).attrs[field].history.has_changes() for field in INDEX_FIELDS
        ) for row in session.dirty)
    if changed:
        tx = session.get_nested_transaction() or session.get_transaction()
        session.info.setdefault(_PENDING, set()).add(tx)


@event.listens_for(db.session.session_factory, "after_commit")
def committed(session):
    tx = session.get_nested_transaction() or session.get_transaction()
    pending = session.info.get(_PENDING)
    if pending and tx in pending:
        if tx.nested:
            pending.add(tx.parent)
        else:
            request_sync(current_app._get_current_object())


@event.listens_for(db.session.session_factory, "after_transaction_end")
def clear_transaction(session, transaction):
    # 回滚（包括保存点回滚）不会把变更标记带到下一次提交。
    pending = session.info.get(_PENDING)
    if pending:
        pending.discard(transaction)
        if not pending:
            session.info.pop(_PENDING)

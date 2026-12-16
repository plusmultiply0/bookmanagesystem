"""正式读者推荐快照。只用线上信号训练，出榜时另行检查库存和旧借阅流水。"""
from collections import Counter
from dataclasses import dataclass, fields
from datetime import date, datetime, timedelta
from hashlib import sha256
from threading import Lock
from time import monotonic

from flask import current_app

from embeddings.books import Book as CatalogBook
from embeddings.config import EmbeddingConfig
from embeddings.index import BookIndex
from libraryms import db
from libraryms.loan_ledger import LoanRecord, catalog_for, owned
from libraryms.models import bookBorrowHistory, bookitem, normalusr
from libraryms.recommendation_events import DEMO_PREFIX, ReaderEvent, enabled
from recommendation.engine import Recommender
from recommendation.events import ZONE, clean, reader_history
from recommendation.profile import Book, build_profile
from recommendation.signals import ProfileConfig
from recommendation.vectors import catalog_vectors


_TRAIN_LOCK = Lock()


def catalog():
    rows = bookitem.query.order_by(bookitem.bid).all()
    counts = Counter(row.isbn for row in rows)
    return {row.isbn: CatalogBook(**{f.name: getattr(row, f.name) for f in fields(CatalogBook)})
            for row in rows if row.isbn and counts[row.isbn] == 1 and row.name}


def eligible(reader, books):
    previous = catalog_for(owned(bookBorrowHistory, reader).all())
    excluded = {b.isbn for b in previous if b}
    return {code for code, b in books.items() if (b.number or 0) > 0} - excluded


def _index():
    try:
        config = EmbeddingConfig.from_env()
        stat = config.index_path.stat()
        return config, (str(config.index_path), config.model_key, stat.st_mtime_ns, stat.st_size)
    except (OSError, ValueError):
        return None, None


def _vectors(config, books):
    if config is None:
        return {}
    try:
        index = BookIndex.load(config.index_path, config.model_key)
        return catalog_vectors(list(books.values()), index)
    except (OSError, ValueError):
        current_app.logger.warning("推荐索引不可用，继续协同和热门召回")
        return {}


@dataclass(repr=False)
class Snapshot:
    books: dict[str, CatalogBook]
    version: str
    catalog_version: str
    cutoff: datetime
    tracking: bool
    config: ProfileConfig
    index: EmbeddingConfig | None

    def shelf_version(self, reader_id):
        # 其他读者浏览一本书只影响下次训练，不能使正在生成的个人精选失效。
        stamp = _activity_stamp(self.cutoff, reader_id) if self.tracking else None
        return self.catalog_version, stamp

    @property
    def metadata(self):
        return {code: Book(b.type, author=b.author, name=b.name, publish=b.publish)
                for code, b in self.books.items()}


def _activity_stamp(cutoff, reader_id=None):
    query = db.session.query(db.func.max(ReaderEvent.id), db.func.count(ReaderEvent.id)).filter(
        ReaderEvent.isbn.isnot(None), ReaderEvent.timestamp_ms < int(cutoff.timestamp() * 1000))
    if reader_id is not None:
        query = query.filter(ReaderEvent.reader_id == reader_id)
    return tuple(query.one())


def snapshot():
    books = catalog()
    tracking = enabled()
    # 事件精度为毫秒。把当前毫秒内已提交的借阅、收藏也纳入本次快照。
    cutoff = datetime.now(ZONE) + timedelta(milliseconds=1)
    stamp = _activity_stamp(cutoff) if tracking else None
    loans = db.session.query(db.func.count(LoanRecord.loan_id)).scalar()
    index, index_stamp = _index()
    config = ProfileConfig.from_env()
    # 数量和价格不影响相似度，返回书单时始终按实时数据读取。
    digest = sha256(repr((tracking, index_stamp, config.model_dump())).encode())
    for code, b in books.items():
        digest.update(repr((code, b.bid, b.text)).encode())
    catalog_version = digest.hexdigest()
    digest.update(repr((stamp, loans)).encode())
    return Snapshot(books, digest.hexdigest(), catalog_version, cutoff, tracking, config, index)


def _events(state, readers):
    if not state.tracking:
        return []
    rows = ReaderEvent.query.filter(ReaderEvent.isbn.isnot(None),
                                    ~ReaderEvent.event_key.startswith(DEMO_PREFIX),
                                    ReaderEvent.timestamp_ms < int(state.cutoff.timestamp() * 1000))
    projected = (dict(event_id=r.id, user_id=f"reader:{r.reader_id}", timestamp_ms=r.timestamp_ms,
                      session_id=r.session_id, action=r.action, source=r.source, isbn=r.isbn,
                      reason="out_of_stock" if r.action == "borrow_rejected" else None) for r in rows)
    events, _ = clean(projected, dict.fromkeys(state.books, date.min), dict.fromkeys(readers, date.min))
    return events


def _train(state):
    readers = [f"reader:{uid}" for uid, in db.session.query(normalusr.nid)]
    events = _events(state, readers)
    model = Recommender.fit(state.metadata, readers, events, state.cutoff,
                            _vectors(state.index, state.books), state.config)
    # 共享相似度只学习真实交互。示例事件只补充所属账号的个人画像。
    if state.tracking:
        demo_ids = db.session.query(ReaderEvent.reader_id).filter(
            ReaderEvent.event_key.startswith(DEMO_PREFIX)).distinct()
        for reader_id, in demo_ids:
            uid = f"reader:{reader_id}"
            if uid not in model.profiles:
                continue
            history, _ = reader_history(reader_id, catalog=dict.fromkeys(state.books, date.min), books_only=True)
            model.profiles[uid] = build_profile(uid, history, state.metadata, state.cutoff, state.config)
            model.borrowed[uid].update(e.isbn for e in history if e.action == "borrow"
                                       and e.timestamp_ms < int(state.cutoff.timestamp()*1000))
    # 采集前的流水只用于匿名热度与已借过滤。与同一次借阅的事件不重复累计。
    counts = (db.session.query(LoanRecord.book_id, db.func.count(LoanRecord.loan_id))
              .filter_by(reader_role="reader", issue=None)
              .filter(db.or_(LoanRecord.request_key.is_(None), ~LoanRecord.request_key.startswith(DEMO_PREFIX)))
              .group_by(LoanRecord.book_id))
    by_id = dict(counts.all())
    for code, book in state.books.items():
        model.index.popularity[code] = max(model.index.popularity[code], by_id.get(book.bid, 0))
    return model


def model_for(state, uid):
    # 同一应用只保留一份短期模型，不在不同数据库或 Flask 测试应用之间共享。
    with _TRAIN_LOCK:
        slot = current_app.extensions.get("recommendation_model")
        if slot:
            version, expires, model = slot
            if version == state.version and monotonic() < expires and uid in model.profiles:
                return model
        model = _train(state)
        current_app.extensions["recommendation_model"] = (state.version, monotonic() + 300, model)
        return model

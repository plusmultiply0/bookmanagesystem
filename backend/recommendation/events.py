"""将服务端事件和已核验的模拟事件分别转成按时间排列的推荐信号。"""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone


ZONE = timezone(timedelta(hours=8))
SEARCH_SOURCES = {"keyword", "semantic", "hybrid", "search"}
ACTIONS = {"search", "impression", "view", "collect", "uncollect", "borrow", "borrow_rejected",
           "return_approved"}


@dataclass(frozen=True, slots=True)
class Event:
    event_id: int
    user_id: str
    timestamp_ms: int
    session_id: str | None
    action: str
    source: str
    isbn: str | None
    results: tuple[str, ...] = ()

    @property
    def day(self):
        return datetime.fromtimestamp(self.timestamp_ms / 1000, ZONE).date()


def clean(rows, catalog, readers):
    """每次只接受一个来源。保留收藏变更的时序，不用期末状态改写历史。"""
    stats = Counter()
    seen, viewed, saved = set(), set(), set()
    events = []
    for row in sorted(rows, key=lambda r: (r["timestamp_ms"], r["event_id"])):
        stats["input"] += 1
        uid, action = row["user_id"], row["action"]
        when, eid = row["timestamp_ms"], row["event_id"]
        code, sid = row.get("isbn"), row.get("session_id")
        if eid in seen:
            stats["duplicate"] += 1
            continue
        seen.add(eid)
        if action not in ACTIONS:
            stats["ignored"] += 1
            continue
        if action == "borrow_rejected" and row.get("reason") != "out_of_stock":
            stats["other_rejection"] += 1
            continue
        day = datetime.fromtimestamp(when / 1000, ZONE).date()
        if uid not in readers or readers[uid] > day:
            stats["invalid_user"] += 1
            continue
        results = ()
        if action in {"search", "impression"}:
            code = None
            if action == "impression":
                results = tuple(dict.fromkeys(i for i in row["results"] if i in catalog and catalog[i] <= day))
                if not results:
                    stats["empty_impression"] += 1
                    continue
        elif not code or code not in catalog or catalog[code] > day:
            stats["invalid_book"] += 1
            continue
        if action == "view":
            key = uid, sid, code
            if sid and key in viewed:
                stats["repeat_view"] += 1
                continue
            viewed.add(key)
            if row["source"] in SEARCH_SOURCES:
                action = "search_click"
        if action in {"collect", "uncollect"}:
            key = uid, code
            if action == "collect":
                if key in saved:
                    stats["repeat_collect"] += 1
                    continue
                saved.add(key)
            else:
                # 读者可能在开始采集前已经收藏，仍需保留取消事件。
                saved.discard(key)
        events.append(Event(eid, uid, when, sid, action, row["source"], code, results))
    stats["output"] = len(events)
    return events, dict(stats)


def reader_history(reader_id, *, catalog=None, books_only=False):
    """仅供服务端按已鉴权的读者编号取历史。不查询 sim_event，不返回账号和令牌。"""
    from libraryms import db
    from libraryms.models import bookitem
    from libraryms.recommendation_events import ReaderEvent

    rows = ReaderEvent.query.filter_by(reader_id=reader_id).order_by(ReaderEvent.timestamp_ms, ReaderEvent.id)
    if books_only:
        # 不加载搜索和曝光的结果列表。搜索点击已由详情事件的 source 标识。
        rows = rows.filter(ReaderEvent.isbn.isnot(None))
    if catalog is None:
        catalog = {code: date.min for code, in db.session.query(bookitem.isbn) if code}
    uid = f"reader:{reader_id}"
    projected = (dict(event_id=r.id, user_id=uid, timestamp_ms=r.timestamp_ms,
                      session_id=r.session_id, action=r.action, source=r.source,
                      isbn=r.isbn, results=r.results or [],
                      reason="out_of_stock" if r.action == "borrow_rejected" else None)
                 for r in rows)
    return clean(projected, catalog, {uid: date.min})

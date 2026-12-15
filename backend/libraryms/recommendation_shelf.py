"""读者书架。只接受已校验的会话，返回与现有借阅、收藏和详情组件兼容的书目。"""
from functools import lru_cache

from flask_jwt_extended import get_jwt
from pydantic import ValidationError

from libraryms import db
from libraryms.account_access import session_account
from libraryms.loan_service import book_details
from libraryms.recommendation_model import eligible, model_for, snapshot
from recommendation.rerank import RerankConfig, personalized_list
from services.ask_limiter import AskLimiter
from services.recommendation_cache import Shelf, ShelfCache, ShelfItem
from services.redis_backend import get_redis


class SessionChanged(Exception):
    pass


@lru_cache(maxsize=1)
def _limiter(backend):
    return AskLimiter(per_minute=5, concurrency=2, backend=backend)


def _config():
    try:
        return RerankConfig.from_env()
    except ValidationError:
        return RerankConfig(recommend_llm_enabled=False)


def _rank(state, uid, available, limit, batch, config, ai, backend):
    model = model_for(state, uid)
    if ai and not model.profiles[uid].cold_start and config.can_generate and config.recommend_llm_enabled:
        # 释放数据库连接后才发出模型请求，返回前重新校验会话与库存。
        db.session.remove()
        with _limiter(backend).slot("recommend:" + uid):
            result = personalized_list(model, uid, available, state.metadata, k=limit,
                                       offset=batch * limit, use_llm=True, config=config)
    else:
        result = personalized_list(model, uid, available, state.metadata, k=limit,
                                   offset=batch * limit, use_llm=ai, config=config)
    items = [ShelfItem(key=state.books[p.hit.isbn].bid, reason=p.reason,
                       reason_source="llm" if p.basis else "local") for p in result.items]
    return Shelf(items=items, cold_start=model.profiles[uid].cold_start, rerank_status=result.status)


def serve(reader, version, limit, batch, *, ai=False):
    uid = f"reader:{reader.nid}"
    state = snapshot()
    available = eligible(reader, state.books)
    by_id = {state.books[code].bid: state.books[code] for code in available}
    pages = min(5, max(1, (len(available) + limit - 1) // limit))
    batch %= pages
    backend = get_redis()
    cache = ShelfCache(backend)
    config = _config()
    active = config.can_generate and config.recommend_llm_enabled
    mode = ("ai", config.model_dump_json(exclude={"llm_api_key"})) if ai else "local"
    shelf_version = state.shelf_version(reader.nid)
    key = cache.key((uid, version), shelf_version, by_id, limit, batch, mode)
    shelf = cache.read(key, set(by_id), limit, ai) if not ai or active else None
    if shelf is None:
        shelf = _rank(state, uid, available, limit, batch, config, ai, backend)
        if ai and active and not shelf.cold_start:
            account = session_account(get_jwt())
            if not account or account[1].role != "reader":
                raise SessionChanged()
            current = snapshot()
            allowed = eligible(account[0], current.books)
            if current.shelf_version(account[0].nid) != shelf_version or allowed != available:
                # 不重复请求模型。按最新数据重算，避免把已借或下架的书发给读者。
                latest = serve(account[0], version, limit, batch)
                return dict(latest, rerank_status="changed")
            by_id = {current.books[code].bid: current.books[code] for code in allowed}
        cache.write(key, shelf)

    items = [dict(book_details(by_id[row.key]), reason=row.reason, reason_source=row.reason_source)
             for row in shelf.items if row.key in by_id]
    return dict(items=items, cold_start=shelf.cold_start, rerank_status=shelf.rerank_status,
                batch=batch, next_batch=(batch + 1) % pages, batches=pages,
                ai_available=active and not shelf.cold_start and len(items) >= 2)

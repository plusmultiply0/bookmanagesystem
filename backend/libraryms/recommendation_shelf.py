"""读者书架。只接受已校验的会话，返回与现有借阅、收藏和详情组件兼容的书目。"""
from libraryms.loan_service import book_details
from libraryms.recommendation_model import eligible, model_for, snapshot
from recommendation.rerank import personalized_list
from services.recommendation_cache import Shelf, ShelfCache, ShelfItem
from services.redis_backend import get_redis


def _rank(state, uid, available, limit, batch):
    model = model_for(state, uid)
    result = personalized_list(model, uid, available, state.metadata, k=limit, offset=batch * limit)
    items = [ShelfItem(key=state.books[p.hit.isbn].bid, reason=p.reason,
                       reason_source="llm" if p.basis else "local") for p in result.items]
    return Shelf(items=items, cold_start=model.profiles[uid].cold_start, rerank_status=result.status)


def serve(reader, version, limit, batch):
    uid = f"reader:{reader.nid}"
    state = snapshot()
    available = eligible(reader, state.books)
    by_id = {state.books[code].bid: state.books[code] for code in available}
    pages = min(5, max(1, (len(available) + limit - 1) // limit))
    batch %= pages
    cache = ShelfCache(get_redis())
    key = cache.key((uid, version), state.version, by_id, limit, batch, "local")
    shelf = cache.read(key, set(by_id), limit, False)
    if shelf is None:
        shelf = _rank(state, uid, available, limit, batch)
        cache.write(key, shelf)

    items = [dict(book_details(by_id[row.key]), reason=row.reason, reason_source=row.reason_source)
             for row in shelf.items if row.key in by_id]
    return dict(items=items, cold_start=shelf.cold_start, rerank_status=shelf.rerank_status,
                batch=batch, next_batch=(batch + 1) % pages, batches=pages)

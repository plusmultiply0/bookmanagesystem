"""缓存排名，书目详情始终来自本次请求的正式馆藏。"""

import json
from hashlib import sha256

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from retrieval.config import RERANKER_REVISION
from retrieval.fusion import Hit
from services.redis_backend import RedisUnavailable


class CachedHit(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)
    bid: int
    rrf_score: float = Field(gt=0)
    vector_score: float | None = Field(ge=-1, le=1)
    bm25_score: float | None = Field(gt=0)
    reranker_score: float | None


ROWS = TypeAdapter(list[CachedHit])


def cache_key(db, config, query, limit, books, lexical, vector):
    catalog = sha256()
    for bid, book in sorted(books.items()):
        catalog.update(json.dumps([bid, book.text], ensure_ascii=False).encode())
    return db.key("hybrid", "v1", query, limit, config.model_dump_json(),
                  RERANKER_REVISION, lexical, vector, catalog.hexdigest())


def read_hits(db, key, books, limit, reranked):
    try:
        raw = db.call("get", key)
        if not raw:
            return None
        rows = ROWS.validate_json(raw)
        if not 0 < len(rows) <= limit or len({r.bid for r in rows}) != len(rows):
            return None
        for row in rows:
            if (row.bid not in books or (row.reranker_score is not None) != reranked
                    or (row.vector_score is None and row.bm25_score is None)):
                return None
        scores = [r.reranker_score if reranked else r.rrf_score for r in rows]
        if scores != sorted(scores, reverse=True):
            return None
        return [Hit(**r.model_dump()) for r in rows]
    except (ValueError, TypeError, RedisUnavailable):
        return None


def write_hits(db, key, hits, ttl):
    try:
        db.call("set", key, json.dumps([vars(h) for h in hits], allow_nan=False), ex=ttl)
    except RedisUnavailable:
        pass

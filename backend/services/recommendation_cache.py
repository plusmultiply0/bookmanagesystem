"""短时缓存推荐编号、顺序及理由。库存、书目详情和会话权限每次重新读取。"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from services.redis_backend import RedisBackend, RedisUnavailable


class ShelfItem(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    key: int = Field(gt=0)
    reason: str = Field(min_length=1, max_length=240)
    reason_source: Literal["local", "llm"]


class Shelf(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    items: list[ShelfItem] = Field(max_length=10)
    cold_start: bool
    rerank_status: str


class ShelfCache:
    def __init__(self, backend: RedisBackend):
        self.backend = backend

    def key(self, owner, version, eligible_ids, limit, batch, mode):
        return self.backend.key("recommendations", "v1", owner, version, tuple(sorted(eligible_ids)),
                                limit, batch, mode)

    def read(self, key: str, eligible_ids: set[int], limit: int, ai: bool) -> Shelf | None:
        try:
            raw = self.backend.call("get", key)
            if not raw:
                return None
            shelf = Shelf.model_validate_json(raw)
        except (ValueError, RedisUnavailable):
            return None
        ids = {item.key for item in shelf.items}
        if (not ids or len(ids) != len(shelf.items) or len(ids) > limit
                or not ids.issubset(eligible_ids)):
            return None
        if ai:
            if shelf.rerank_status not in {"reranked", "partial"} or shelf.cold_start:
                return None
        elif shelf.rerank_status != "local" or any(i.reason_source != "local" for i in shelf.items):
            return None
        return shelf

    def write(self, key: str, shelf: Shelf) -> None:
        # 超时、限流、模型异常等临时回退结果不占用 AI 缓存。
        if not shelf.items or shelf.rerank_status not in {"local", "partial", "reranked"}:
            return
        try:
            self.backend.call("set", key, shelf.model_dump_json(), ex=min(self.backend.config.redis_cache_ttl, 300))
        except RedisUnavailable:
            pass

"""对同一组问题分开测量未命中、命中和并发命中的检索时间。"""

import json
import math
import os
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from uuid import uuid4

from embeddings.books import load_books
from embeddings.config import EmbeddingConfig
from retrieval.config import RetrievalConfig
from scripts.evaluate_retrieval import StrictHybrid, cases_for
from services.redis_backend import RedisBackend, RedisConfig
from services.semantic_search_service import SemanticSearchService


def main():
    os.environ.update(HF_HUB_OFFLINE="1", RAG_ENABLED="false")
    embedding = EmbeddingConfig.from_env()
    queries = [case["query"] for case in cases_for(load_books())]
    prefix = "bookms-benchmark:" + uuid4().hex
    config = RedisConfig.from_env()
    if config.redis_host not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("仅允许在本地 Redis 上评测")
    backend = RedisBackend(config.model_copy(update={"redis_enabled": True, "redis_key_prefix": prefix}))
    vector = SemanticSearchService(embedding, backend)
    settings = RetrievalConfig.from_env().model_copy(update={
        "hybrid_cache_enabled": True, "reranker_enabled": False,
    })
    service = StrictHybrid(settings, vector_factory=lambda: vector, backend=backend)

    def run(query):
        start = perf_counter()
        ids = [row.key for row in service.search(query, 5)]
        return ids, (perf_counter() - start) * 1000

    def require_hit(*args):
        raise RuntimeError("混合检索缓存未命中")

    try:
        backend.call("ping")
        run("预热检索模型")
        baseline = None
        for mode, workers in (("miss", 1), ("hit", 1), ("concurrent_hit", 4)):
            with ThreadPoolExecutor(workers) as pool:
                rows, times = zip(*pool.map(run, queries))
            if baseline is not None and rows != baseline:
                raise RuntimeError("缓存前后的结果不一致")
            if mode == "miss":
                baseline = rows
                # 禁止回源以确认后两轮实际命中混合排名，而非下层向量缓存。
                service._rank = require_hit
            print(json.dumps({"mode": mode, "queries": len(rows), "workers": workers,
                              "p95_ms": round(sorted(times)[math.ceil(len(times) * .95)-1], 2)}))
    finally:
        try:
            keys = list(backend.client.scan_iter(match=prefix + ":*"))
            if keys:
                backend.client.unlink(*keys)
        finally:
            backend.close()


if __name__ == "__main__":
    main()

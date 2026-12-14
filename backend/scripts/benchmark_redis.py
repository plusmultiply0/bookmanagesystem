"""比较同一向量模型、索引和书目下的热查询。只读正式书目，不调用生成模型。"""

import argparse
from math import ceil
from statistics import median
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from embeddings.config import EmbeddingConfig
from services.redis_backend import RedisBackend, RedisConfig
from services.semantic_search_service import SemanticSearchService


def measure(service, query):
    started = perf_counter()
    results = service.search(query, 5)
    return (perf_counter() - started) * 1000, [(b.key, b.score) for b in results]


def report(label, delays):
    p95 = sorted(delays)[ceil(len(delays) * 0.95) - 1]
    print(f"{label}  n={len(delays)}  p50={median(delays):.2f}ms  p95={p95:.2f}ms")


def benchmark(runs, query):
    config = EmbeddingConfig.from_env()
    settings = RedisConfig.from_env()
    if not settings.redis_enabled:
        raise SystemExit("请在 backend/.env 启用 Redis")
    db = RedisBackend(settings.model_copy(update={"redis_key_prefix": "bookms-bench:" + uuid4().hex}))
    try:
        if db.health()["status"] != "ok":
            raise SystemExit("请先检查 Redis 连接")
        plain = SemanticSearchService(config)
        cached = SemanticSearchService(config, db)
        cached.encoder = plain.encoder
        cold_ms, baseline = measure(plain, query)
        if not baseline:
            raise SystemExit("需要至少一条匹配当前向量索引的正式书目")
        _, primed = measure(cached, query)
        if primed != baseline:
            raise RuntimeError("预热时结果发生变化，请在索引稳定时重试")
        print(f"device={plain.encoder.device}  cold={cold_ms:.1f}ms  matches={len(baseline)}")
        normal, hits = [], []
        with patch.object(plain.encoder, "encode_query", wraps=plain.encoder.encode_query) as encode:
            for i in range(runs):
                pair = [(plain, normal), (cached, hits)]
                for service, samples in pair if i % 2 else reversed(pair):
                    elapsed, rows = measure(service, query)
                    if rows != baseline:
                        raise RuntimeError("排序结果与基线不一致")
                    samples.append(elapsed)
            if encode.call_count != runs:
                raise RuntimeError("缓存未持续命中，请检查 Redis 与过期时间")
        report("local", normal)
        report("redis", hits)
        print(f"p50 ratio={median(normal) / median(hits):.2f}x  consistent=True")
    finally:
        if db.client:
            try:
                # 只清除本次随机前缀的排序缓存。
                keys = list(db.client.scan_iter(match=db.config.redis_key_prefix + ":*"))
                if keys:
                    db.client.unlink(*keys)
            finally:
                db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--query", default="想读关于星际探索的科幻小说")
    args = parser.parse_args()
    if not 1 <= args.runs <= 500 or not args.query.strip():
        parser.error("runs 允许 1 至 500，查询词不能为空")
    benchmark(args.runs, args.query)

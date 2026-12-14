"""在固定的正式馆藏上测量检索质量，不访问对话模型或共享缓存。"""

import json
import math
import os
from hashlib import sha256
from statistics import mean
from time import perf_counter

from embeddings.books import load_books
from embeddings.config import BACKEND_DIR, EmbeddingConfig
from services.semantic_search_service import SemanticSearchService


DATA = BACKEND_DIR / "evaluation"


def catalog_version(books):
    rows = sorted((book.bid, book.text) for book in books)
    return sha256(json.dumps(rows, ensure_ascii=False).encode()).hexdigest()


def cases_for(books):
    if catalog_version(books) != (DATA / "catalog.sha256").read_text().strip():
        raise ValueError("馆藏与评测集不一致，请先复核相关书号和书目版本")
    cases = json.loads((DATA / "retrieval_queries.json").read_text(encoding="utf-8"))
    ids = {b.bid for b in books}
    if not cases or any(not c["relevant"] or set(c["relevant"]) - ids for c in cases):
        raise ValueError("评测集缺少有效的相关图书")
    return cases


def metrics(predicted, relevant):
    relevant = set(relevant)
    ranks = [i for i, bid in enumerate(dict.fromkeys(predicted[:5]), 1) if bid in relevant]
    ideal = sum(1 / math.log2(i + 2) for i in range(min(5, len(relevant))))
    return {
        "Recall@5": len(ranks) / len(relevant),
        "MRR@5": 1 / ranks[0] if ranks else 0,
        "NDCG@5": sum(1 / math.log2(i + 1) for i in ranks) / ideal,
    }


def evaluate(search, cases):
    search(cases[0]["query"], 5)  # 单独预热
    times, scores = [], []
    for case in cases:
        start = perf_counter()
        rows = search(case["query"], 5)
        times.append((perf_counter() - start) * 1000)
        scores.append(metrics([r.key for r in rows], case["relevant"]))
    return {
        "queries": len(scores),
        **{key: round(mean(s[key] for s in scores), 4) for key in scores[0]},
        "p95_ms": round(sorted(times)[math.ceil(len(times) * .95) - 1], 2),
    }


def main():
    os.environ.update(HF_HUB_OFFLINE="1", REDIS_ENABLED="false", RAG_ENABLED="false")
    service = SemanticSearchService(EmbeddingConfig.from_env())
    result = evaluate(service.search, cases_for(load_books()))
    print(json.dumps({"vector": result, "device": service.encoder.device}))


if __name__ == "__main__":
    main()

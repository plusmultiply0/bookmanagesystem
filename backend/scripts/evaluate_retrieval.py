"""在固定的正式馆藏上测量检索质量，不访问对话模型或共享缓存。"""

import argparse
import json
import math
import os
from dataclasses import replace
from functools import partial
from hashlib import sha256
from statistics import mean
from time import perf_counter

from embeddings.books import load_books
from embeddings.config import BACKEND_DIR, EmbeddingConfig
from embeddings.index import text_hash
from retrieval.config import RetrievalConfig
from schemas.book import BookResponse
from services.hybrid_search_service import HybridSearchService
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


class StrictHybrid(HybridSearchService):
    def _rank(self, query, limit, books):
        hits, complete = super()._rank(query, limit, books)
        if not complete:
            raise RuntimeError("出现检索降级，不能计入正常评测")
        return hits, complete


def main():
    os.environ.update(HF_HUB_OFFLINE="1", REDIS_ENABLED="false", RAG_ENABLED="false")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("all", "vector", "bm25", "hybrid", "rerank"), default="all")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--limit", type=int, help="仅快速检查前 N 条")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit 必须为正整数")
    vector = SemanticSearchService(replace(EmbeddingConfig.from_env(), device=args.device))
    books = load_books()
    cases = cases_for(books)[:args.limit]
    expected = {b.bid: text_hash(b.text) for b in books}
    cfg = RetrievalConfig.from_env().model_copy(update={"reranker_device": args.device})
    modes = ("bm25", "vector", "hybrid", "rerank") if args.mode == "all" else [args.mode]
    for mode in modes:
        if mode == "bm25":
            from retrieval.bm25_index import BM25Index
            index = BM25Index.load()
            if index.hashes != expected:
                raise ValueError("BM25 索引过期，请重建")

            def search(query, k):
                current = {b.bid: b for b in load_books()}
                return [BookResponse.model_validate(current[bid]) for bid, _ in index.rank(query, current)[:k]]
        else:
            with vector._inference_lock:
                index = vector._get_index()
                if dict(zip(index.ids, index.hashes)) != expected:
                    raise ValueError("向量索引过期，请重建")
            if mode == "vector":
                search = vector.search
            else:
                settings = cfg.model_copy(update={"reranker_enabled": mode == "rerank"})
                service = StrictHybrid(settings, vector_factory=lambda: vector)
                if service._bm25().hashes != expected:
                    raise ValueError("BM25 索引过期，请重建")
                # 四个算法比较原始排序，排除页面和问答层的分类约束。
                search = partial(service.search, filter_category=False)
        result = evaluate(search, cases)
        if catalog_version(load_books()) != catalog_version(books):
            raise RuntimeError("评测期间馆藏发生变化，请重新评测")
        if mode != "bm25":
            result["vector_device"] = vector.encoder.device
        if mode == "rerank":
            result["reranker_device"] = service.reranker.device
            if service.reranker.device == "cuda":
                import torch
                result["peak_mib"] = round(torch.cuda.max_memory_allocated() / 1024**2)
        print(json.dumps({mode: result}), flush=True)


if __name__ == "__main__":
    main()

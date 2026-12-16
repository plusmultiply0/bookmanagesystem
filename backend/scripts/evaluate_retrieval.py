"""在固定的正式馆藏上测量检索质量，不访问对话模型或共享缓存。"""

import argparse
import json
import math
import os
from collections import defaultdict
from dataclasses import replace
from datetime import date
from functools import partial
from hashlib import sha256
from pathlib import Path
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
KINDS = ("title", "author", "category", "description")
ORIGINAL_LAST_BID = 77  # 固定快照中 1–77 为初始书目，78–840 为扩容书目。


def catalog_version(books):
    rows = sorted((book.bid, book.text) for book in books)
    return sha256(json.dumps(rows, ensure_ascii=False).encode()).hexdigest()


def queries_version(cases):
    return sha256(json.dumps(cases, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def cases_for(books):
    if catalog_version(books) != (DATA / "catalog.sha256").read_text().strip():
        raise ValueError("馆藏与评测集不一致，请先复核相关书号和书目版本")
    cases = json.loads((DATA / "retrieval_queries.json").read_text(encoding="utf-8"))
    validate_cases(cases, books)
    return cases


def validate_cases(cases, books):
    """在切分或计分前核对整份标注。书名和描述的答案由标注者判定。"""
    if not isinstance(cases, list) or not cases:
        raise ValueError("检索评测集为空或格式不正确")
    ids = {b.bid for b in books}
    queries = set()
    for n, case in enumerate(cases, 1):
        if not isinstance(case, dict) or case.get("kind") not in KINDS:
            raise ValueError(f"第 {n} 条查询类型无效")
        query = case.get("query")
        if not isinstance(query, str) or not query.strip() or query.strip() in queries:
            raise ValueError(f"第 {n} 条查询为空或重复")
        queries.add(query.strip())
        relevant = case.get("relevant")
        if (not isinstance(relevant, list) or not relevant
                or any(type(i) is not int or i not in ids for i in relevant)
                or len(set(relevant)) != len(relevant)):
            raise ValueError(f"相关书号缺失、无效或重复：{query}")
        if case["kind"] not in ("author", "category"):
            continue
        category = case.get("category")
        author = case.get("author")
        if case["kind"] == "author" and (not isinstance(author, str) or not author.strip()):
            raise ValueError(f"缺少作者：{query}")
        if case["kind"] == "category" and not category:
            raise ValueError(f"缺少分类：{query}")
        expected = {b.bid for b in books if (not category or b.type == category)
                    and (not author or author in (b.author or ""))}
        # 部分译著的作者栏没有国别，地区限定题仅自动核对分类，具体作者另行复核。
        if case["kind"] == "category" and case.get("region"):
            if not set(relevant) <= expected:
                raise ValueError(f"地区限定题含其他分类：{query}")
        elif set(relevant) != expected:
            raise ValueError(f"作者或分类标注与馆藏不符：{query}")


def metrics(predicted, relevant):
    relevant = set(relevant)
    ranks = [i for i, bid in enumerate(predicted[:5], 1)
             if bid in relevant and bid not in predicted[:i - 1]]
    ideal = sum(1 / math.log2(i + 2) for i in range(min(5, len(relevant))))
    return {
        "Hit@5": int(bool(ranks)),
        "Recall@5": len(ranks) / len(relevant),
        "Recall@5_max": min(1, 5 / len(relevant)),
        "MRR@5": 1 / ranks[0] if ranks else 0,
        "NDCG@5": sum(1 / math.log2(i + 1) for i in ranks) / ideal,
    }


def summarize(scores):
    return {
        "queries": len(scores),
        **{key: round(mean(s[key] for s in scores), 4) for key in scores[0]},
    }


def evaluate(search, cases):
    search(cases[0]["query"], 5)  # 单独预热
    times, scores, misses = [], [], []
    kinds, scopes = defaultdict(list), defaultdict(list)
    for case in cases:
        start = perf_counter()
        rows = search(case["query"], 5)
        times.append((perf_counter() - start) * 1000)
        relevant = case["relevant"]
        score = metrics([r.key for r in rows], relevant)
        scores.append(score)
        kinds[case.get("kind", "other")].append(score)
        if max(relevant) <= ORIGINAL_LAST_BID:
            scope = "original_only"
        elif min(relevant) > ORIGINAL_LAST_BID:
            scope = "added_only"
        else:
            scope = "mixed"
        scopes[scope].append(score)
        if not score["Hit@5"]:
            misses.append(case["query"])
    return {
        **summarize(scores),
        "p95_ms": round(sorted(times)[math.ceil(len(times) * .95) - 1], 2),
        "by_kind": {key: summarize(group) for key, group in kinds.items()},
        "by_scope": {key: summarize(group) for key, group in scopes.items()},
        "misses": misses,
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
    parser.add_argument("--output", type=Path, help="完成所选方案后将分组结果写入 JSON 文件")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit 必须为正整数")
    vector = SemanticSearchService(replace(EmbeddingConfig.from_env(), device=args.device))
    books = load_books()
    cases = cases_for(books)[:args.limit]
    expected = {b.bid: text_hash(b.text) for b in books}
    cfg = RetrievalConfig.from_env().model_copy(update={"reranker_device": args.device})
    modes = ("bm25", "vector", "hybrid", "rerank") if args.mode == "all" else [args.mode]
    report = {
        "date": date.today().isoformat(),
        "catalog_size": len(books), "catalog_sha256": catalog_version(books),
        "queries": len(cases),
        "queries_sha256": queries_version(cases),
        "relevance_labels": sum(len(c["relevant"]) for c in cases),
        "unique_relevant_books": len({i for c in cases for i in c["relevant"]}),
        "cutoff": 5, "cache": False, "filter_category": False,
        "vector_model": vector.config.model_key, "reranker_model": cfg.reranker_model,
        "measures": {},
    }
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
        report["measures"][mode] = result
        print(json.dumps({mode: result}, ensure_ascii=False), flush=True)
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

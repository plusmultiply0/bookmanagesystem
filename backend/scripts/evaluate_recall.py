"""用隔离的模拟批次和本地向量索引评估多路召回，不连接线上数据库。"""
import argparse
import json
from datetime import datetime
from pathlib import Path

from embeddings.config import EmbeddingConfig
from embeddings.index import BookIndex
from recommendation.dataset import VALIDATION, load_stage2
from recommendation.engine import Recommender
from recommendation.evaluation import snapshot
from recommendation.events import ZONE
from recommendation.signals import ProfileConfig
from recommendation.recall_evaluation import evaluate_recall
from recommendation.rerank import personalized_list
from recommendation.vectors import snapshot_vectors
from scripts.reader_simulation.inputs import seed_catalog


def preview(data, vectors, uid, *, use_llm=False):
    history = snapshot(data, VALIDATION)
    if uid not in history.borrowed:
        raise ValueError("请选择验证切点时已注册的模拟读者")
    cutoff = datetime.combine(VALIDATION, datetime.min.time(), tzinfo=ZONE)
    model = Recommender.fit(data.books, history.borrowed, data.events, cutoff, vectors, ProfileConfig())
    result = personalized_list(model, uid, history.available, data.books, use_llm=use_llm)
    items = []
    for pick in result.items:
        hit = pick.hit
        book = data.books[hit.isbn]
        items.append({"isbn": hit.isbn, "name": book.name, "author": book.author,
                      "score": round(hit.score, 6), "original_rank": pick.original_rank,
                      "reason": pick.reason, "reason_source": "llm" if pick.basis else "local",
                      "basis": pick.basis,
                      "ranks": {match.channel: match.rank for match in hit.matches}})
    accepted = sum(p.basis is not None for p in result.items)
    comparison = {
        "model_reasons": accepted,
        "local_reasons": len(items) - accepted,
        "entered_top_k": sum(p.original_rank > len(items) for p in result.items),
        "changed_positions": sum(rank != p.original_rank for rank, p in enumerate(result.items, 1)),
    }
    return {"batch": data.batch_id, "cutoff": cutoff.isoformat(), "reader": uid,
            "cold_start": model.profiles[uid].cold_start, "matched_vectors": len(vectors),
            "rerank_status": result.status, "comparison": comparison, "items": items}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output", type=Path, help="写入新的汇总 JSON，已有文件不会覆盖")
    mode.add_argument("--preview", metavar="模拟读者编号", help="在验证切点预览单个模拟读者的前十本书")
    parser.add_argument("--llm", action="store_true",
                        help="仅在单人预览时请求模型重排，可能产生模型调用费用")
    args = parser.parse_args()
    if args.llm and args.preview is None:
        parser.error("--llm 仅可与 --preview 一起使用")
    try:
        data = load_stage2()
        cfg = EmbeddingConfig.from_env()
        vectors = {}
        if cfg.index_path.is_file():
            index = BookIndex.load(cfg.index_path, cfg.model_key)
            vectors = snapshot_vectors(data.books, seed_catalog(include_details=True), index)
        if args.preview is not None:
            print(json.dumps(preview(data, vectors, args.preview, use_llm=args.llm), ensure_ascii=False, indent=2))
            return
        if not vectors:
            raise ValueError("模拟馆藏未匹配任何图书向量，请核对初始化文件与索引")
        report = evaluate_recall(data, vectors)
        report["index"] = {"model": index.model_name, "matched": len(vectors),
                           "books": len(data.books), "dimensions": index.vectors.shape[1]}
        output = json.dumps(report, ensure_ascii=False, indent=2)
        if args.output:
            with args.output.open("x", encoding="utf8", newline="\n") as f:
                f.write(output + "\n")
        print(output)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.error(f"请检查模拟批次、本地索引与输出路径。{exc}")


if __name__ == "__main__":
    main()

"""用隔离的模拟批次和本地向量索引评估多路召回，不连接线上数据库。"""
import argparse
import json
from pathlib import Path

from embeddings.config import EmbeddingConfig
from embeddings.index import BookIndex
from recommendation.dataset import load_stage2
from recommendation.recall_evaluation import evaluate_recall
from recommendation.vectors import snapshot_vectors
from scripts.reader_simulation.inputs import seed_catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="写入新的汇总 JSON，已有文件不会覆盖")
    args = parser.parse_args()
    try:
        cfg = EmbeddingConfig.from_env()
        index = BookIndex.load(cfg.index_path, cfg.model_key)
        data = load_stage2()
        vectors = snapshot_vectors(data.books, seed_catalog(include_details=True), index)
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

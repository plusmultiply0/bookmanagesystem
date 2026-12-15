"""在隔离的第二批模拟数据上复现推荐基线，不连接数据库和外部模型。"""
import argparse
import json
from pathlib import Path

from recommendation.dataset import load_stage2
from recommendation.evaluation import evaluate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, default=10, choices=range(1, 51), metavar="1..50")
    parser.add_argument("--repeats", type=int, default=5, choices=range(1, 101), metavar="1..100")
    parser.add_argument("--output", type=Path, help="首次写入汇总 JSON，已有文件不会覆盖")
    args = parser.parse_args()
    try:
        report = evaluate(load_stage2(), args.k, args.repeats)
        output = json.dumps(report, ensure_ascii=False, indent=2)
        if args.output:
            with args.output.open("x", encoding="utf8", newline="\n") as f:
                f.write(output + "\n")
        print(output)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(f"请检查模拟批次或输出路径。{exc}")


if __name__ == "__main__":
    main()

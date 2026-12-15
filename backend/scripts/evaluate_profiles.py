"""仅在验证集比较读者兴趣画像的分类预测能力，不连接线上数据库或模型。"""
import argparse
import json
from pathlib import Path

from recommendation.dataset import load_stage2
from recommendation.profile_evaluation import evaluate_profiles


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="首次写入汇总 JSON，已有文件不会覆盖")
    args = parser.parse_args()
    try:
        output = json.dumps(evaluate_profiles(load_stage2()), ensure_ascii=False, indent=2)
        if args.output:
            with args.output.open("x", encoding="utf8", newline="\n") as f:
                f.write(output + "\n")
        print(output)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(f"请检查模拟批次或输出路径。{exc}")


if __name__ == "__main__":
    main()

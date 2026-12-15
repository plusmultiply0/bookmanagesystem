"""校验并清洗本地第二阶段模拟读者批次。"""
import argparse
import json

from recommendation.dataset import export_splits, load_stage2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="另存本地脱敏模拟事件分区")
    args = parser.parse_args()
    try:
        data = load_stage2()
        if args.export:
            export_splits(data)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(f"请检查第二阶段模拟数据或运行 python -m scripts.reader_simulation --stage 2。{exc}")
    print(json.dumps(data.summary(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

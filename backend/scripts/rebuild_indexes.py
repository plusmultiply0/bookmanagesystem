"""同步正式馆藏的向量索引和 BM25 索引。"""

import argparse
import logging

from sqlalchemy.exc import SQLAlchemyError


def run(*, check=False):
    parser = argparse.ArgumentParser(description="只读检查双索引覆盖情况。" if check else __doc__)
    if not check:
        parser.add_argument("--rebuild", action="store_true", help="忽略旧索引，全量重新编码和分词")
        parser.add_argument("--dry-run", action="store_true", help="仅计算变更规模，不加载模型或写入文件")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        from services.index_maintenance import maintain

        ok = maintain(check=check, **vars(args))
    except ImportError as exc:
        parser.error(f"请安装 requirements-ai.txt 和 requirements-retrieval.txt。{exc}")
    except SQLAlchemyError:
        parser.error("无法读取正式馆藏，请检查数据库连接和表结构")
    except (OSError, RuntimeError, ValueError) as exc:
        parser.error(str(exc))
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    run()

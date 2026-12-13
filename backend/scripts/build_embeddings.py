"""从正式书目增量生成本地图书向量索引。"""

import argparse
import logging

from sqlalchemy.exc import SQLAlchemyError

from embeddings.books import load_books
from embeddings.config import EmbeddingConfig
from embeddings.encoder import EmbeddingEncoder
from embeddings.index import BookIndex, build_index


def build(config: EmbeddingConfig, rebuild: bool = False) -> None:
    path = config.index_path
    previous = None
    if not rebuild and path.exists():
        previous = BookIndex.load(path, config.model_key)
    books = load_books()
    texts = {book.bid: text for book in books if (text := book.text)}
    encoder = EmbeddingEncoder(config)
    index, stats = build_index(texts, config.model_key, encoder.encode, previous)
    if previous is None or stats.encoded or stats.removed:
        index.save(path)

    print(f"模型 {config.model}，推理设备 {encoder.device or '无需加载'}")
    print(
        f"正式书目 {len(books)} 本，编码 {stats.encoded}，复用 {stats.reused}，"
        f"移除 {stats.removed}，跳过空文本 {len(books) - len(texts)}"
    )
    print(f"索引 {index.vectors.shape}  {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="忽略旧索引，重新编码全部图书")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        build(EmbeddingConfig.from_env(), args.rebuild)
    except SQLAlchemyError:
        parser.error("无法读取正式书目，请检查 MySQL 和 DATABASE_URL")
    except (ValueError, RuntimeError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

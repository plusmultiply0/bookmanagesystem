"""用自然语言在本地图书索引中检索，显示余弦相似度。"""

import argparse
import logging

from sqlalchemy.exc import SQLAlchemyError

from embeddings.books import load_books
from embeddings.config import EmbeddingConfig
from embeddings.encoder import EmbeddingEncoder
from embeddings.index import BookIndex, text_hash


def search(config: EmbeddingConfig, query: str, top_k: int) -> None:
    if not query.strip() or top_k < 1:
        raise ValueError("搜索内容不能为空，--top-k 必须为正整数")
    if not config.index_path.is_file():
        raise ValueError("没有图书索引，请先运行 python -m scripts.build_embeddings")
    index = BookIndex.load(config.index_path, config.model_key)
    # 修改、删除或复用 bid 后，旧向量不能用于给新书目打分。
    hashes = dict(zip(index.ids, index.hashes))
    books = {}
    stale = False
    for book in load_books():
        text = book.text
        if not text:
            continue
        if hashes.get(book.bid) == text_hash(text):
            books[book.bid] = book
        else:
            stale = True
    if stale or len(books) != len(hashes):
        logging.warning("书目已变更，仅展示仍匹配的记录。请运行 python -m scripts.build_embeddings 更新索引")
    if not books:
        print("索引中暂无可检索的图书")
        return

    encoder = EmbeddingEncoder(config)
    vector = encoder.encode_query(query)
    print(f"推理设备 {encoder.device}，搜索内容 {query.strip()}")
    found = 0
    for bid, score in index.search(vector, len(index.ids)):
        if bid not in books:
            continue
        book = books[bid]
        found += 1
        print(f"{found}. {score:.4f}  [{bid}] 《{book.name or '未命名'}》 {book.author or ''}")
        if found == top_k:
            break


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="自然语言搜索内容")
    parser.add_argument("--top-k", type=int, default=5, help="返回结果数量，默认 5")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        search(EmbeddingConfig.from_env(), args.query, args.top_k)
    except SQLAlchemyError:
        parser.error("无法读取正式书目，请检查 MySQL 和 DATABASE_URL")
    except (ValueError, RuntimeError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

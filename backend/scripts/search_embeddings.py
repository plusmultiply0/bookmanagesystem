"""用自然语言在本地图书索引中检索，显示余弦相似度。"""

import argparse
import logging

from sqlalchemy.exc import SQLAlchemyError

from embeddings.config import EmbeddingConfig
from services.semantic_search_service import SemanticSearchService


def search(config: EmbeddingConfig, query: str, top_k: int) -> None:
    service = SemanticSearchService(config)
    books = service.search(query, top_k)
    if not books:
        print("索引中暂无可检索的图书")
        return

    print(f"推理设备 {service.encoder.device}，搜索内容 {query.strip()}")
    for rank, book in enumerate(books, 1):
        print(f"{rank}. {book.score:.4f}  [{book.key}] 《{book.name or '未命名'}》 {book.author or ''}")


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

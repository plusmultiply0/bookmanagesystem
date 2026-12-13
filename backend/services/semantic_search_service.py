"""供命令行和 Web 接口共用的图书语义检索。"""

import logging

from embeddings.books import load_books
from embeddings.config import EmbeddingConfig
from embeddings.encoder import EmbeddingEncoder
from embeddings.index import BookIndex, text_hash
from schemas.book import SemanticBookResponse


logger = logging.getLogger(__name__)


class SemanticSearchService:
    def __init__(self, config: EmbeddingConfig):
        self.config = config
        self.encoder = EmbeddingEncoder(config)

    def _get_index(self) -> BookIndex:
        if not self.config.index_path.is_file():
            raise ValueError("没有图书索引，请先运行 python -m scripts.build_embeddings")
        return BookIndex.load(self.config.index_path, self.config.model_key)

    def search(self, query: str, top_k: int = 10) -> list[SemanticBookResponse]:
        if not query.strip() or top_k < 1:
            raise ValueError("搜索内容不能为空，top_k 必须为正整数")
        index = self._get_index()
        if not index.ids.size:
            return []

        vector = self.encoder.encode_query(query.strip())
        ranked = index.search(vector, len(index.ids))
        # 推理完成后再读取正式书目，避免占用数据库连接并获取最新库存。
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
            logger.warning("书目已变更，仅展示仍匹配的记录。请运行 python -m scripts.build_embeddings 更新索引")

        # 先排除已删除、文本变化或复用编号的书，再按原始相似度顺序补足结果。
        results = []
        for bid, score in ranked:
            if bid in books:
                results.append(SemanticBookResponse.model_validate({**vars(books[bid]), "score": score}))
                if len(results) == top_k:
                    break
        return results

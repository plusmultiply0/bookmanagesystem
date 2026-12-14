"""中文关键词和本地语义检索，可独立降级。"""

import logging
from functools import lru_cache
from threading import Lock

from embeddings.books import load_books
from embeddings.index import text_hash
from retrieval.config import INDEX_PATH, RetrievalConfig
from retrieval.fusion import fuse
from retrieval.reranker import Reranker
from schemas.book import HybridBookResponse
from services.semantic_search_service import get_search_service


logger = logging.getLogger(__name__)
UNAVAILABLE = (ImportError, OSError, ValueError, RuntimeError, AssertionError)


class HybridSearchService:
    def __init__(self, config, path=INDEX_PATH, vector_factory=get_search_service):
        self.config = config
        self.path = path
        self.vector_factory = vector_factory
        self._signature = self._index = None
        self._lock = Lock()
        self.reranker = Reranker(config) if config.reranker_enabled else None

    def _rerank(self, query, hits, books):
        if self.reranker and hits:
            try:
                return self.reranker.rerank(query, hits, books)
            except UNAVAILABLE as error:
                logger.warning("重排暂不可用，保留融合排名 (%s)", type(error).__name__)
        return hits

    def _bm25(self):
        from retrieval.bm25_index import BM25Index

        with self._lock:
            stat = self.path.stat()
            signature = stat.st_ino, stat.st_mtime_ns, stat.st_size
            if self._signature != signature:
                self._index = BM25Index.load(self.path)
                self._signature = signature
            return self._index

    def search(self, query, top_k=None):
        cfg = self.config
        query = query.strip()
        limit = cfg.reranker_top_k if top_k is None else top_k
        if not query or limit < 1:
            raise ValueError("请填写有效的搜索内容和数量")
        try:
            vector, hashes = self.vector_factory().rank(query)
        except UNAVAILABLE as error:
            vector = None
            logger.warning("向量检索暂不可用 (%s)", type(error).__name__)

        books = {b.bid: b for b in load_books() if b.text}
        try:
            lexical = self._bm25().rank(query, books)
        except UNAVAILABLE as error:
            if vector is None:
                raise RuntimeError("两个检索索引均不可用") from error
            lexical = []
            logger.warning("BM25 暂不可用 (%s)", type(error).__name__)

        semantic = [(bid, score) for bid, score in vector or ()
                    if bid in books and hashes.get(bid) == text_hash(books[bid].text)]
        hits = fuse(lexical[:max(limit, cfg.hybrid_bm25_top_k)],
                    semantic[:max(limit, cfg.hybrid_vector_top_k)], cfg)
        hits = hits[:max(limit, cfg.hybrid_fusion_top_k)]
        hits = self._rerank(query, hits, books)
        return [HybridBookResponse.model_validate({**vars(books[h.bid]), **vars(h)})
                for h in hits[:limit]]


@lru_cache(maxsize=1)
def get_hybrid_service():
    return HybridSearchService(RetrievalConfig.from_env())

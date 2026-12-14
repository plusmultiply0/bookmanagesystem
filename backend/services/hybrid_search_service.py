"""中文关键词和本地语义检索，可独立降级。"""

import logging
import re
from functools import lru_cache
from threading import Lock

from embeddings.books import load_books
from embeddings.index import text_hash
from retrieval.cache import cache_key, read_hits, write_hits
from retrieval.config import INDEX_PATH, RetrievalConfig
from retrieval.fusion import fuse
from retrieval.reranker import Reranker
from schemas.book import HybridBookResponse
from services.redis_backend import get_redis
from services.semantic_search_service import get_search_service


logger = logging.getLogger(__name__)
UNAVAILABLE = (ImportError, OSError, ValueError, RuntimeError, AssertionError)


def filter_catalog(query, hits, books):
    """先筛明确的分类要求，再取前 K 本。完整书名和普通主题词不触发限制。"""
    if "《" in query or any(b.name == query for b in books.values()):
        return hits
    categories = {b.type for b in books.values() if b.type and len(b.type) >= 2
                  and b.type not in {"小说", "其他"}
                  and (b.type + "小说" in query or b.type + "类" in query)}
    if not categories:
        return hits
    selected = [h for h in hits if books[h.bid].type in categories]
    # 仅解释紧邻分类的地区词，并以作者栏明确的地区标记为准。
    countries = {"日本": "日", "美国": "美", "英国": "英", "德国": "德", "法国": "法"}
    tags = {tag for name, short in countries.items() for genre in categories
            if name + genre in query or name + "的" + genre in query for tag in (name, short)}
    if tags:
        selected = [h for h in selected
                    if tags.intersection(re.findall(r"[【\[]([^\]】]+)[\]】]", books[h.bid].author or ""))]
    return selected


class HybridSearchService:
    def __init__(self, config, path=INDEX_PATH, vector_factory=get_search_service, backend=None):
        self.db = backend if backend and backend.enabled and config.hybrid_cache_enabled else None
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

    def _key(self, query, limit, books):
        if not self.db:
            return None
        try:
            version = self.vector_factory().version()
            if version:
                return cache_key(self.db, self.config, query, limit, books, self._bm25().version, version)
        except UNAVAILABLE:
            pass
        return None

    def search(self, query, top_k=None, *, filter_category=True):
        cfg = self.config
        query = query.strip()
        limit = cfg.reranker_top_k if top_k is None else top_k
        if not query or limit < 1:
            raise ValueError("请填写有效的搜索内容和数量")
        books = {b.bid: b for b in load_books() if b.text}
        key = self._key(query, limit, books)
        window = max(limit, cfg.hybrid_fusion_top_k)
        hits = read_hits(self.db, key, books, window, cfg.reranker_enabled) if key else None
        if hits is None:
            hits, complete = self._rank(query, limit, books)
            if complete and hits and key and key == self._key(query, limit, books):
                write_hits(self.db, key, hits, cfg.hybrid_cache_ttl)
        if filter_category:
            hits = filter_catalog(query, hits, books)
        return [HybridBookResponse.model_validate({**vars(books[h.bid]), **vars(h)})
                for h in hits[:limit]]

    def _rank(self, query, limit, books):
        cfg = self.config
        complete = True
        try:
            vector, hashes = self.vector_factory().rank(query)
        except UNAVAILABLE as error:
            complete = False
            vector = None
            logger.warning("向量检索暂不可用 (%s)", type(error).__name__)

        try:
            lexical = self._bm25().rank(query, books)
        except UNAVAILABLE as error:
            if vector is None:
                raise RuntimeError("两个检索索引均不可用") from error
            complete = False
            lexical = []
            logger.warning("BM25 暂不可用 (%s)", type(error).__name__)

        semantic = [(bid, score) for bid, score in vector or ()
                    if bid in books and hashes.get(bid) == text_hash(books[bid].text)]
        hits = fuse(lexical[:max(limit, cfg.hybrid_bm25_top_k)],
                    semantic[:max(limit, cfg.hybrid_vector_top_k)], cfg)
        hits = hits[:max(limit, cfg.hybrid_fusion_top_k)]
        hits = self._rerank(query, hits, books)
        if self.reranker and any(h.reranker_score is None for h in hits):
            complete = False
        return hits, complete


@lru_cache(maxsize=1)
def get_hybrid_service():
    return HybridSearchService(RetrievalConfig.from_env(), backend=get_redis())

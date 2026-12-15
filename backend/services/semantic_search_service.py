"""供命令行和 Web 接口共用的图书语义检索。"""

import json
import logging
from hashlib import sha256
from threading import Lock

from embeddings.books import load_books
from embeddings.config import EmbeddingConfig
from embeddings.encoder import EmbeddingEncoder
from embeddings.index import BookIndex, text_hash
from schemas.book import SemanticBookResponse
from services.redis_backend import RedisUnavailable, get_redis


logger = logging.getLogger(__name__)


class SemanticSearchService:
    def __init__(self, config: EmbeddingConfig, backend=None):
        self.config = config
        self.backend = backend if backend and backend.enabled else None
        self._fingerprint = None
        self.encoder = EmbeddingEncoder(config)
        self._inference_lock = Lock()
        self._index: BookIndex | None = None
        self._signature: tuple[int, int, int] | None = None

    def encode_documents(self, texts):
        """后台增量更新复用查询模型，推理和设备回退共用一把锁。"""
        with self._inference_lock:
            return self.encoder.encode(texts)

    def _get_index(self) -> BookIndex:
        path = self.config.index_path
        try:
            stat = path.stat()
        except FileNotFoundError as error:
            raise ValueError("没有图书索引，请先运行 python -m scripts.build_embeddings") from error
        signature = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
        if self._index is None or signature != self._signature:
            # 构建脚本原子替换文件。只有新索引校验通过，才更新缓存和文件签名。
            self._index = BookIndex.load(path, self.config.model_key)
            if self.backend:
                digest = sha256(self._index.model_name.encode())
                for values in (self._index.ids, self._index.hashes, self._index.vectors):
                    digest.update(values.tobytes())
                self._fingerprint = digest.hexdigest()
            self._signature = signature
        return self._index

    def version(self):
        with self._inference_lock:
            self._get_index()
            return self._fingerprint

    def _ranking(self, index, query):
        db = self.backend
        if db:
            key = db.key("ranking", self._fingerprint, query)
            try:
                raw = db.call("get", key)
                if raw:
                    rows = json.loads(raw)
                    if (isinstance(rows, list) and len(rows) == len(index.ids)
                            and all(type(i) is int and type(s) in (int, float) and -1 <= s <= 1
                                    for i, s in rows)
                            and {i for i, _ in rows} == set(index.ids)
                            and all(a[1] >= b[1] for a, b in zip(rows, rows[1:]))):
                        return rows
            except (RedisUnavailable, ValueError, TypeError, RecursionError):
                pass
        ranked = index.search(self.encoder.encode_query(query), len(index.ids))
        if db:
            try:
                # 整份排序可复用于不同 top_k，并在下架或书目信息变化时顺延补足。
                db.call("set", key, json.dumps(ranked, separators=(",", ":")), ex=db.config.redis_cache_ttl)
            except RedisUnavailable:
                pass
        return ranked

    def rank(self, query):
        # 首次加载和 CUDA 回退都会修改编码器状态，单进程内串行推理。
        with self._inference_lock:
            index = self._get_index()
            if not index.ids.size:
                return [], {}
            ranked = self._ranking(index, query.strip())
            return ranked, dict(zip(index.ids, index.hashes))

    def search(self, query: str, top_k: int = 10) -> list[SemanticBookResponse]:
        if not query.strip() or top_k < 1:
            raise ValueError("搜索内容不能为空，top_k 必须为正整数")
        ranked, hashes = self.rank(query)
        if not ranked:
            return []

        # 推理完成后再读取正式书目，避免占用数据库连接并获取最新库存。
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


_service: SemanticSearchService | None = None
_service_lock = Lock()


def get_search_service() -> SemanticSearchService:
    """首次语义请求时创建实例，后续请求复用进程内的模型和索引。"""
    global _service
    with _service_lock:
        if _service is None:
            _service = SemanticSearchService(EmbeddingConfig.from_env(), get_redis())
        return _service

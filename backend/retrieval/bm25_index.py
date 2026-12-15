"""仅持久化可验证的词项和书目摘要，不反序列化 Python 对象。"""

import json
import math
import re
from hashlib import sha256
from tempfile import NamedTemporaryFile
from pathlib import Path

from rank_bm25 import BM25Okapi

from embeddings.index import text_hash
from retrieval.config import INDEX_PATH
from retrieval.tokenizer import document, exact_term, tokenize


FORMAT = "jieba-0.42.1-v1"


class PositiveBM25(BM25Okapi):
    def _calc_idf(self, nd):
        # 使用 log(1 + ...) 形式，在小馆藏和同类专库中仍保留公共词的正权重。
        self.idf = {word: math.log1p((self.corpus_size - count + .5) / (count + .5))
                    for word, count in nd.items()}


class BM25Index:
    def __init__(self, rows):
        if not isinstance(rows, list):
            raise ValueError("BM25 索引格式无效")
        self.hashes = {}
        corpus = []
        for row in rows:
            if (not isinstance(row, list) or len(row) != 3 or type(row[0]) is not int
                    or row[0] in self.hashes or not isinstance(row[1], str)
                    or not re.fullmatch("[a-f0-9]{64}", row[1])
                    or not isinstance(row[2], list) or not row[2]
                    or not all(isinstance(t, str) and t for t in row[2])):
                raise ValueError("BM25 索引记录无效")
            self.hashes[row[0]] = row[1]
            corpus.append(row[2])
        self.model = PositiveBM25(corpus) if corpus else None
        self.rows = rows
        self.version = sha256(self._data()).hexdigest()

    @classmethod
    def build(cls, books, previous=None):
        # 相同文本沿用原分词，仍以当前全部文档重新计算 IDF 和平均长度。
        cached = {(bid, digest): tokens for bid, digest, tokens in previous.rows} if previous else {}
        rows = []
        for book in books:
            digest = text_hash(book.text)
            tokens = cached.get((book.bid, digest)) or document(book)
            if tokens:
                rows.append([book.bid, digest, tokens])
        return cls(rows)

    def _data(self):
        return json.dumps([FORMAT, self.rows], ensure_ascii=False, separators=(",", ":")).encode()

    def save(self, path=INDEX_PATH):
        path.parent.mkdir(exist_ok=True, parents=True)
        tmp = NamedTemporaryFile(dir=path.parent, delete=False)
        try:
            with tmp:
                tmp.write(self._data())
            Path(tmp.name).replace(path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)

    @classmethod
    def load(cls, path=INDEX_PATH):
        data = json.loads(path.read_bytes())
        if not isinstance(data, list) or len(data) != 2 or data[0] != FORMAT:
            raise ValueError("请重建 BM25 索引")
        return cls(data[1])

    def rank(self, query, books):
        if self.model is None:
            return []
        scores = self.model.get_scores(list(dict.fromkeys(tokenize(query))) or [exact_term(query)])
        # 先跳过已下架、编号复用或文本有变化的书，再截断候选。
        hits = [(bid, float(score)) for bid, score in zip(self.hashes, scores)
                if score > 0 and bid in books and text_hash(books[bid].text) == self.hashes[bid]]
        return sorted(hits, key=lambda hit: (-hit[1], hit[0]))

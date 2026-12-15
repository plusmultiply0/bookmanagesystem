"""根据本地图书索引生成兴趣方向，不加载编码器，不保存读者向量。"""

from collections import Counter
from collections.abc import Mapping, Sequence

import numpy as np

from embeddings.books import Book
from embeddings.index import BookIndex, text_hash
from recommendation.profile import Interests


def catalog_vectors(books: Sequence[Book], index: BookIndex) -> dict[str, np.ndarray]:
    """通过正式书目 ID 和文本摘要核对向量。重号、缺失、索引过期的书不参与。"""
    counts = Counter(b.isbn for b in books)
    rows = {int(bid): i for i, bid in enumerate(index.ids)}
    result = {}
    for book in books:
        row = rows.get(book.bid)
        if (book.isbn and counts[book.isbn] == 1 and row is not None
                and index.hashes[row] == text_hash(book.text)):
            result[book.isbn] = index.vectors[row]
    return result


def interest_vector(interests: Interests, vectors: Mapping[str, np.ndarray]) -> np.ndarray | None:
    """向量只包含有可靠索引的书，空画像或相反方向相互抵消时交由其他召回策略处理。"""
    matches = [(vectors[isbn], score) for isbn, score in interests.book_scores.items()
               if isbn in vectors and score > 0]
    if not matches:
        return None
    rows, weights = zip(*matches)
    center = np.average(rows, axis=0, weights=weights)
    norm = np.linalg.norm(center)
    if not np.isfinite(norm) or norm < 1e-8:
        return None
    return (center / norm).astype(np.float32)

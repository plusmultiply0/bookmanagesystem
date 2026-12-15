"""基于隐式反馈的图书协同过滤。训练完成后仅保留书目邻居。"""
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from math import log1p

import numpy as np

from recommendation.profile import Profile


@dataclass(frozen=True)
class ItemCF:
    neighbors: dict[str, tuple[tuple[str, float], ...]]

    @classmethod
    def fit(cls, profiles: Mapping[str, Profile], *, max_neighbors: int = 80) -> "ItemCF":
        if max_neighbors < 1:
            raise ValueError("邻居数量必须为正数")
        histories = [profiles[uid].history.book_scores for uid in sorted(profiles)]
        codes = sorted({code for books in histories for code in books})
        if not codes:
            return cls({})

        positions = {code: i for i, code in enumerate(codes)}
        matrix = np.zeros((len(codes), len(histories)), dtype=np.float64)
        for j, books in enumerate(histories):
            for code, score in books.items():
                matrix[positions[code], j] = log1p(score)
        present = (matrix > 0).astype(np.float64)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        matrix /= np.where(norms > 0, norms, 1)

        neighbors = {}
        # 按书分块。至少两位共同读者才算邻居，小样本的余弦相似度进一步收缩。
        for start in range(0, len(codes), 256):
            block = slice(start, start + 256)
            common = present[block] @ present.T
            scores = (matrix[block] @ matrix.T) * common / (common + 5)
            scores[common < 2] = 0
            for i, row in enumerate(scores, start):
                row[i] = 0
                order = np.argsort(-row, kind="stable")[:max_neighbors]
                neighbors[codes[i]] = tuple((codes[j], float(row[j])) for j in order if row[j] > 0)
        return cls(neighbors)

    def scores(self, profile: Profile, candidates: set[str]) -> dict[str, float]:
        result = Counter()
        for code, score in sorted(profile.history.book_scores.items()):
            for neighbor, similarity in self.neighbors.get(code, ()):
                if neighbor in candidates:
                    result[neighbor] += log1p(score) * similarity
        return dict(result)

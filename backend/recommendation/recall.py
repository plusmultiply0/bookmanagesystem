"""三路召回共用同一个可借候选集合。每路保留原始分数和稳定的名次。"""
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from recommendation.itemcf import ItemCF
from recommendation.profile import Profile
from recommendation.vectors import semantic_scores


CHANNEL_DEPTH = 100


@dataclass(frozen=True)
class Channels:
    itemcf: dict[str, float]
    semantic: dict[str, float]
    popular: dict[str, float]


def _top(scores: dict[str, float], depth: int) -> dict[str, float]:
    ranking = sorted(scores, key=lambda code: (-scores[code], code))
    return {code: scores[code] for code in ranking[:depth]}


@dataclass(frozen=True)
class RecallIndex:
    itemcf: ItemCF
    vectors: Mapping[str, np.ndarray]
    popularity: Mapping[str, int]

    def recall(self, profile: Profile, available: set[str], borrowed: set[str],
               *, depth: int = CHANNEL_DEPTH) -> Channels:
        """available 由调用方按当前馆藏和库存提供。收藏、浏览和缺货意愿不等于借过。"""
        if depth < 1:
            raise ValueError("每路召回深度必须为正数")
        pool = available - borrowed
        # 无借阅记录的书仍可用于补齐候选，按 ISBN 固定顺序，不虚构热度。
        popular = {code: self.popularity.get(code, 0) for code in pool}
        return Channels(
            _top(self.itemcf.scores(profile, pool), depth),
            _top(semantic_scores(profile.history, pool, self.vectors), depth),
            _top(popular, depth),
        )

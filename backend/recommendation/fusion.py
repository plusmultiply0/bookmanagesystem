"""加权倒数排名融合。原始分数仅作解释，不跨通道直接相加。"""
from collections import defaultdict
from dataclasses import dataclass
from math import isfinite

from recommendation.profile import Profile
from recommendation.recall import Channels, RecallIndex


RRF_OFFSET = 20


@dataclass(frozen=True)
class Weights:
    itemcf: float = 1
    semantic: float = 1
    popular: float = 1

    def __post_init__(self):
        if not all(isfinite(w) and w > 0 for w in (self.itemcf, self.semantic, self.popular)):
            raise ValueError("三路融合权重必须是有限正数")


@dataclass(frozen=True, slots=True)
class Match:
    channel: str
    rank: int
    raw_score: float
    contribution: float


@dataclass(frozen=True, slots=True)
class Recommendation:
    isbn: str
    score: float
    matches: tuple[Match, ...]

    @property
    def reason(self) -> str:
        if not self.matches:
            return "馆藏有可借副本"
        return {
            "itemcf": "关注过相似图书的读者也对这本书感兴趣",
            "semantic": "图书内容与你的阅读兴趣相近",
            "popular": "根据馆藏借阅热度推荐",
        }[self.matches[0].channel]


def fuse(channels: Channels, weights: Weights, k: int) -> list[Recommendation]:
    if k < 1:
        raise ValueError("推荐数量必须为正数")
    matches = defaultdict(list)
    for name in ("itemcf", "semantic", "popular"):
        weight = getattr(weights, name)
        for rank, (code, score) in enumerate(getattr(channels, name).items(), 1):
            # 从未借出的书可补空位，不因 ISBN 靠前获得热门分。
            if score > 0:
                matches[code].append(Match(name, rank, score, weight / (RRF_OFFSET + rank)))

    scores = {code: sum(m.contribution for m in evidence) for code, evidence in matches.items()}
    order = sorted(scores, key=lambda code: (-scores[code], code))[:k]
    result = [Recommendation(code, scores[code],
                             tuple(sorted(matches[code], key=lambda m: -m.contribution)))
              for code in order]
    if len(result) < k:
        for code in channels.popular:
            if code not in scores:
                result.append(Recommendation(code, 0, ()))
                if len(result) == k:
                    break
    return result


def recommend(index: RecallIndex, profile: Profile, available: set[str], borrowed: set[str],
              *, k: int = 10, weights: Weights = Weights()) -> list[Recommendation]:
    channels = index.recall(profile, available, borrowed, depth=max(100, k))
    return fuse(channels, weights, k)

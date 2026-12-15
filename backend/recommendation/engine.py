"""在同一时间切点训练三路召回，出榜时再应用可借库存。"""
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

import numpy as np

from recommendation.events import Event, ZONE
from recommendation.fusion import Recommendation, Weights, fuse
from recommendation.itemcf import ItemCF
from recommendation.profile import Book, Profile, build_profile
from recommendation.recall import CHANNEL_DEPTH, Channels, RecallIndex
from recommendation.signals import ProfileConfig


@dataclass(frozen=True, repr=False)
class Recommender:
    index: RecallIndex
    catalog: set[str]
    profiles: dict[str, Profile]
    borrowed: dict[str, set[str]]

    @classmethod
    def fit(cls, books: Mapping[str, Book], readers: Iterable[str], events: Iterable[Event],
            cutoff: datetime, vectors: Mapping[str, np.ndarray], config: ProfileConfig) -> "Recommender":
        """输入同一来源的已清洗事件和切点已注册的读者。缺货书仍可作历史兴趣种子。"""
        if cutoff.utcoffset() is None:
            raise ValueError("训练切点必须包含时区")
        day = cutoff.astimezone(ZONE).date()
        end = int(cutoff.timestamp() * 1000)
        catalog = {code for code, book in books.items() if book.available_on <= day}
        borrowed = {uid: set() for uid in readers}
        histories, popularity = defaultdict(list), Counter()
        for event in events:
            if (event.user_id not in borrowed or event.timestamp_ms >= end
                    or event.isbn not in catalog or event.day < books[event.isbn].available_on):
                continue
            histories[event.user_id].append(event)
            if event.action == "borrow":
                # 排除已借和统计热度不依赖画像中借阅信号的权重。
                borrowed[event.user_id].add(event.isbn)
                popularity[event.isbn] += 1

        profiles = {uid: build_profile(uid, histories[uid], books, cutoff, config) for uid in borrowed}
        index = RecallIndex(ItemCF.fit(profiles), vectors, popularity)
        return cls(index, catalog, profiles, borrowed)

    def channels(self, uid: str, available: set[str], *, depth: int = CHANNEL_DEPTH) -> Channels:
        return self.index.recall(self.profiles[uid], self.catalog & available, self.borrowed[uid], depth=depth)

    def recommend(self, uid: str, available: set[str], *, k: int = 10,
                  weights: Weights = Weights()) -> list[Recommendation]:
        return fuse(self.channels(uid, available, depth=max(k, CHANNEL_DEPTH)), weights, k)

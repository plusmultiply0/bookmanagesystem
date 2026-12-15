"""线上与离线共用同一种画像。只使用行为和可观察的书目字段。"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime

from recommendation.events import Event
from recommendation.signals import ProfileConfig, Signal, weighted_signals


@dataclass(frozen=True)
class Book:
    category: str | None
    available_on: date = date.min
    copies: int = 0
    author: str | None = None
    name: str | None = None
    publish: str | None = None


@dataclass(frozen=True)
class Interests:
    book_scores: dict[str, float]
    categories: dict[str, float]
    authors: dict[str, float]
    evidence: dict[str, int]


@dataclass(frozen=True)
class Profile:
    history: Interests
    recent: Interests

    @property
    def cold_start(self) -> bool:
        return not self.history.book_scores


def _shares(scores: Counter) -> dict[str, float]:
    total = sum(scores.values())
    return {key: scores[key] / total for key in sorted(scores, key=lambda k: (-scores[k], k))}


def _aggregate(signals: Iterable[Signal], books: Mapping[str, Book]) -> Interests:
    scores, evidence = Counter(), Counter()
    for signal in signals:
        if signal.isbn in books:
            scores[signal.isbn] += signal.score
            evidence[signal.action] += 1

    categories, authors = Counter(), Counter()
    for isbn, score in scores.items():
        book = books[isbn]
        # 署名按馆藏原文合并空白，避免误拆译名和联合作者。
        category = " ".join((book.category or "").split())
        author = " ".join((book.author or "").split())
        if category:
            categories[category] += score
        if author:
            authors[author] += score
    return Interests(dict(scores), _shares(categories), _shares(authors), dict(evidence))


def build_profile(uid: str, events: Iterable[Event], books: Mapping[str, Book],
                  cutoff: datetime, config: ProfileConfig) -> Profile:
    """近期兴趣是独立的窗口摘要，不与全部历史相加。库存不足不影响历史信号。"""
    signals = weighted_signals(uid, events, cutoff, config)
    recent = (s for s in signals if s.age_days <= config.recommend_recent_days)
    return Profile(_aggregate(signals, books), _aggregate(recent, books))

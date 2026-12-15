"""在时间切点生成固定候选池，用未来三个月内的首次借阅评价排序。"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from itertools import combinations
from math import log2
from random import Random
from statistics import mean

from .dataset import END, TEST, VALIDATION


@dataclass
class Snapshot:
    cutoff: date
    categories: dict[str, str]
    available: set[str]
    borrowed: dict[str, set]
    collected: dict[str, set]
    popularity: Counter

    def candidates(self, uid):
        return sorted(self.available - self.borrowed[uid])

    def preferences(self, uid):
        # 复现个人中心的借阅历史 + 当前有效收藏类别频次，按类别名固定平分顺序。
        codes = sorted(self.borrowed[uid]) + sorted(self.collected[uid])
        counts = Counter(self.categories[c] for c in codes if c in self.categories)
        return sorted(counts, key=lambda c: (-counts[c], c))[:3]


def snapshot(data, cutoff):
    stock = {code: book.copies for code, book in data.books.items() if book.available_on <= cutoff}
    readers = {uid for uid, joined in data.readers.items() if joined <= cutoff}
    borrowed = {u: set() for u in readers}
    collected = {u: set() for u in readers}
    popularity = Counter()
    for e in data.events:
        if e.day >= cutoff:
            break
        if e.action == "borrow":
            borrowed[e.user_id].add(e.isbn)
            popularity[e.isbn] += 1
            stock[e.isbn] -= 1
        elif e.action == "return_approved":
            stock[e.isbn] += 1
        elif e.action == "collect":
            collected[e.user_id].add(e.isbn)
        elif e.action == "uncollect":
            collected[e.user_id].discard(e.isbn)
    # 缺货书仍提供历史偏好，但不能进入可借候选。
    categories = {c: data.books[c].category for c in stock}
    available = {c for c in stock if stock[c] > 0}
    return Snapshot(cutoff, categories, available, borrowed, collected, popularity)


def targets(data, history, end):
    relevant, excluded = defaultdict(set), Counter()
    for e in data.events:
        if e.action != "borrow" or not history.cutoff <= e.day < end:
            continue
        if e.user_id not in history.borrowed:
            excluded["new_user"] += 1
        elif e.isbn not in history.available:
            excluded["unavailable"] += 1
        elif e.isbn in history.borrowed[e.user_id]:
            excluded["already_borrowed"] += 1
        else:
            relevant[e.user_id].add(e.isbn)
    return dict(relevant), dict(excluded)


def recommend(history, uid, method, k, seed):
    pool = history.candidates(uid)
    rng = Random(f"{seed}:{uid}")
    if method == "random":
        return rng.sample(pool, min(len(pool), k))

    def hot(code):
        return -history.popularity[code], code

    if method == "popular":
        return sorted(pool, key=hot)[:k]
    tags = history.preferences(uid)
    if method == "category_popular":
        return sorted(pool, key=lambda c: (history.categories[c] not in tags, *hot(c)))[:k]
    if method not in {"legacy", "category_random"}:
        raise ValueError("未知基线")
    groups = [[c for c in pool if history.categories[c] == tag] for tag in tags]
    for group in groups:
        rng.shuffle(group)
    if method == "legacy":
        return [group[-1] for group in groups if group][:k]
    ranking = []
    while any(groups) and len(ranking) < k:
        ranking.extend(group.pop() for group in groups if group)
    if len(ranking) < k:
        remaining = sorted(set(pool) - set(ranking))
        ranking.extend(rng.sample(remaining, min(k - len(ranking), len(remaining))))
    return ranking[:k]


def relevance_metrics(ranking, truth, k):
    if not truth or len(ranking) != len(set(ranking)) or len(ranking) > k:
        raise ValueError("需要非空标签和不重复的前 K 个结果")
    ranks = [r for r, code in enumerate(ranking, 1) if code in truth]
    ideal = sum(1 / log2(r + 1) for r in range(1, min(len(truth), k) + 1))
    return {
        "recall": len(ranks) / len(truth),
        "precision": len(ranks) / k,
        "hit_rate": float(bool(ranks)),
        "ndcg": sum(1 / log2(r + 1) for r in ranks) / ideal,
    }


def metrics(history, ranking, truth, k):
    relevance = relevance_metrics(ranking, truth, k)
    categories = [history.categories[c] for c in ranking]
    denom = sum(history.popularity[c] + 1 for c in history.categories)
    return {
        **relevance,
        "diversity": mean(a != b for a, b in combinations(categories, 2)) if len(categories) > 1 else 0,
        "novelty_bits": mean(log2(denom / (history.popularity[c] + 1)) for c in ranking) if ranking else 0,
        "list_size": len(ranking),
    }


def measure(history, relevant, method, k, seed):
    return measure_rankings(history, relevant, k, lambda uid: recommend(history, uid, method, k, seed))


def measure_rankings(history, relevant, k, rank):
    union, rows = set(), []
    for uid in sorted(relevant):
        ranking = rank(uid)
        if not set(ranking).issubset(history.available) or history.borrowed[uid].intersection(ranking):
            raise ValueError("推荐包含不可用或已借过书目")
        union.update(ranking)
        rows.append(metrics(history, ranking, relevant[uid], k))
    if not rows:
        raise ValueError("本窗口没有可评估的未来借阅")
    return {**{key: mean(row[key] for row in rows) for key in rows[0]},
            "coverage": len(union) / len(history.available)}


def evaluate(data, k=10, repeats=5):
    if k < 1 or repeats < 1:
        raise ValueError("k 和重复次数须大于零")
    report = {"dataset": data.summary(), "k": k, "seeds": list(range(repeats))}
    for split, cutoff, end in (("validation", VALIDATION, TEST), ("test", TEST, END)):
        history = snapshot(data, cutoff)
        relevant, excluded = targets(data, history, end)
        results = {}
        for method in ("legacy", "random", "popular", "category_random", "category_popular"):
            seeds = [0] if method in {"popular", "category_popular"} else report["seeds"]
            runs = [measure(history, relevant, method, k, s) for s in seeds]
            results[method] = {key: round(mean(r[key] for r in runs), 6) for key in runs[0]}
        report[split] = {
            "start": cutoff.isoformat(), "end_exclusive": end.isoformat(),
            "available_books": len(history.available), "registered": len(history.borrowed),
            "evaluated_users": len(relevant), "target_pairs": sum(map(len, relevant.values())),
            "excluded": excluded, "baselines": results,
        }
    return report

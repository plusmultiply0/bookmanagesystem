"""只用训练行为构建画像，用验证窗口内可推荐的未来借阅分类评价画像。"""

from collections import defaultdict
from datetime import datetime
from statistics import mean

from recommendation.dataset import Dataset, TEST, VALIDATION
from recommendation.evaluation import relevance_metrics, snapshot, targets
from recommendation.events import ZONE
from recommendation.profile import build_profile
from recommendation.signals import ProfileConfig


HALF_LIVES = (14, 30, 60, 90, 180, 365)
K = 3


def _measure(rankings, truth):
    scores = [relevance_metrics(rankings[uid][:K], truth[uid], K) for uid in sorted(truth)]
    return {key: round(mean(row[key] for row in scores), 6) for key in scores[0]}


def evaluate_profiles(data: Dataset):
    history = snapshot(data, VALIDATION)
    relevant, excluded = targets(data, history, TEST)
    if not relevant:
        raise ValueError("验证窗口没有可评估的未来借阅")
    truth = {uid: {history.categories[isbn] for isbn in codes} for uid, codes in relevant.items()}
    cutoff = datetime.combine(VALIDATION, datetime.min.time(), tzinfo=ZONE)
    histories = defaultdict(list)
    for event in data.events:
        if event.day >= VALIDATION:
            break
        if event.isbn:
            histories[event.user_id].append(event)

    results = {}
    for days in (None, *HALF_LIVES):
        config = ProfileConfig(recommend_half_life_days=days)
        profiles = {uid: build_profile(uid, histories[uid], data.books, cutoff, config)
                    for uid in history.borrowed}
        rankings = {uid: list(profiles[uid].history.categories) for uid in truth}
        results[str(days) if days else "no_decay"] = _measure(rankings, truth)

    # 只在预先约定的有限半衰期中选择。相同 NDCG 时先看召回率，再选较短的窗口。
    best = max(HALF_LIVES, key=lambda d: (results[str(d)]["ndcg"], results[str(d)]["recall"], -d))
    return {
        "batch": data.batch_id,
        "validation": {"start": VALIDATION.isoformat(), "end_exclusive": TEST.isoformat(),
                       "registered": len(profiles), "evaluated_users": len(truth),
                       "target_books": sum(map(len, relevant.values())),
                       "target_categories": sum(map(len, truth.values())), "excluded": excluded},
        "k_categories": K,
        "weights": config.weights,
        "recent_days": config.recommend_recent_days,
        "profile_counts": {"history": sum(not p.cold_start for p in profiles.values()),
                           "recent": sum(bool(p.recent.book_scores) for p in profiles.values()),
                           "cold_start": sum(p.cold_start for p in profiles.values())},
        "borrow_and_collection_frequency": _measure({u: history.preferences(u) for u in truth}, truth),
        "half_life_days": results,
        "selected_days_by_ndcg": best,
    }

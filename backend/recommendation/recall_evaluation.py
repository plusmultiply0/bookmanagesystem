"""以验证集的未来借阅比较三路召回和融合参数，测试集留给最终评估。"""
from dataclasses import asdict
from datetime import datetime
from statistics import mean

from recommendation.dataset import Dataset, VALIDATION, TEST
from recommendation.engine import Recommender
from recommendation.evaluation import measure, measure_rankings, snapshot, targets
from recommendation.events import ZONE
from recommendation.fusion import RRF_OFFSET, Weights, fuse
from recommendation.recall import CHANNEL_DEPTH
from recommendation.signals import ProfileConfig


K = 10
GRID = (Weights(1, 1, 1), Weights(2, 2, 1), Weights(2, 1, 2),
        Weights(1, 2, 2), Weights(1, 1, 2), Weights(1, 1, 4))


def _rounded(metrics):
    return {key: round(value, 6) for key, value in metrics.items()}


def _candidate_stats(channels, relevant):
    pools = {uid: set(c.itemcf) | set(c.semantic) | set(c.popular) for uid, c in channels.items()}
    return _rounded({
        "union_recall": mean(len(pool & relevant[uid]) / len(relevant[uid]) for uid, pool in pools.items()),
        "mean_union_size": mean(map(len, pools.values())),
        **{name + "_recall": mean(len(set(getattr(c, name)) & relevant[uid]) / len(relevant[uid])
                                  for uid, c in channels.items())
           for name in ("itemcf", "semantic", "popular")},
    })


def evaluate_recall(data: Dataset, vectors):
    history = snapshot(data, VALIDATION)
    relevant, excluded = targets(data, history, TEST)
    if not relevant:
        raise ValueError("验证窗口没有可评估的未来借阅")
    cutoff = datetime.combine(VALIDATION, datetime.min.time(), tzinfo=ZONE)
    report = {
        "batch": data.batch_id, "k": K, "channel_depth": CHANNEL_DEPTH, "rrf_offset": RRF_OFFSET,
        "validation": {"start": VALIDATION.isoformat(), "end_exclusive": TEST.isoformat(),
                       "registered": len(history.borrowed), "available": len(history.available),
                       "available_with_vector": len(history.available.intersection(vectors)),
                       "evaluated_users": len(relevant), "target_pairs": sum(map(len, relevant.values())),
                       "excluded": excluded},
        "baselines": {method: _rounded(measure(history, relevant, method, K, 0))
                      for method in ("popular", "category_popular")},
        "runs": [],
    }
    trials = []
    for days in (365, None):
        model = Recommender.fit(data.books, history.borrowed, data.events, cutoff, vectors,
                                ProfileConfig(recommend_half_life_days=days))
        if model.borrowed != history.borrowed or model.index.popularity != history.popularity:
            raise ValueError("借阅历史与基线切点不一致")
        channels = {uid: model.channels(uid, history.available, depth=CHANNEL_DEPTH) for uid in sorted(relevant)}

        def evaluate(rank):
            return _rounded(measure_rankings(history, relevant, K, rank))

        run = {
            "half_life_days": days, "candidates": _candidate_stats(channels, relevant),
            "itemcf": evaluate(lambda uid: list(channels[uid].itemcf)[:K]),
            "semantic": evaluate(lambda uid: list(channels[uid].semantic)[:K]),
            "fusion": [],
        }
        for weights in GRID:
            result = evaluate(lambda uid: [r.isbn for r in fuse(channels[uid], weights, K)])
            trial = {"weights": asdict(weights), "metrics": result}
            run["fusion"].append(trial)
            trials.append({"half_life_days": days, **trial})
        report["runs"].append(run)
    # 固定选择次序，同分时沿用较早的实验设置。
    report["selected"] = max(trials, key=lambda t: tuple(t["metrics"][key]
                                                        for key in ("ndcg", "recall", "coverage")))
    return report

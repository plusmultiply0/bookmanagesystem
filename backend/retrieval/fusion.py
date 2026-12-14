from dataclasses import dataclass


@dataclass
class Hit:
    bid: int
    rrf_score: float = 0
    bm25_score: float | None = None
    vector_score: float | None = None
    reranker_score: float | None = None


def fuse(lexical, semantic, cfg):
    """只按各自的排名融合，不相加两个检索器的原始分。"""
    hits = {}
    for channel, weight, rows in (("bm25_score", cfg.bm25_weight, lexical),
                                  ("vector_score", cfg.vector_weight, semantic)):
        seen = set()
        for bid, score in rows:
            if bid in seen:
                continue
            seen.add(bid)
            hit = hits.setdefault(bid, Hit(bid))
            hit.rrf_score += weight / (cfg.hybrid_rrf_k + len(seen))
            setattr(hit, channel, score)
    return sorted(hits.values(), key=lambda h: (-h.rrf_score, h.bid))

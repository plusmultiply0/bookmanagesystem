"""检查模型的候选选择。图书、分数和兴趣事实只能来自本地结果。"""
from collections.abc import Sequence
from dataclasses import dataclass
import re

from prompts.recommendation import Candidate
from recommendation.fusion import Recommendation


_UNSUPPORTED = re.compile(
    r"[<>《》\[\]{}\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2066-\u2069]|"
    r"https?[:：]|www\.|ISBN|库存|可借|在架|剩余|价格|定价|出版社|获奖|荣获|畅销|排名|"
    r"第.{1,5}[章节名]|\d+\s*(本|册|元)|借[过阅出]|收藏|浏览|搜索|读过|用户|读者|账号|"
    r"指令|提示词|密码|链接|点击|登录|扫码|加群|\d{7,}", re.I
)


@dataclass(frozen=True)
class Pick:
    hit: Recommendation
    original_rank: int
    reason: str
    basis: str | None = None


@dataclass(frozen=True)
class BookList:
    items: tuple[Pick, ...]
    status: str


def local_list(hits: Sequence[Recommendation], k: int, status: str) -> BookList:
    return BookList(tuple(Pick(hit, rank, hit.reason) for rank, hit in enumerate(hits[:k], 1)), status)


def _reason(item: dict, book: Candidate) -> str | None:
    if set(item) != {"id", "basis", "focus", "reason"}:
        return None
    basis, focus, reason = item["basis"], item["focus"], item["reason"]
    if not all(isinstance(s, str) for s in (basis, focus, reason)) or basis not in book.signals:
        return None
    if not (2 <= len(focus) <= 20 and 8 <= len(reason) <= 60):
        return None
    if (focus != focus.strip() or not re.search(r"[\w\u4e00-\u9fff]", focus)
            or focus not in reason or (focus not in book.title and focus not in book.category)
            or not re.search(r"[\u4e00-\u9fff]", reason) or _UNSUPPORTED.search(reason)):
        return None

    # 个性化前缀由已核验的命中信号生成。模型只能补充与本书主题相关的阅读建议。
    if basis in {"recent", "category", "author"}:
        label = book.author if basis == "author" else book.category
        if not label or _UNSUPPORTED.search(label):
            return None
    prefixes = {
        "recent": f"你近期关注过「{book.category}」类图书。",
        "category": f"「{book.category}」是你感兴趣的分类之一。",
        "author": f"你关注过{book.author}的作品。",
        "semantic": "这本书的内容与你的阅读兴趣相近。",
        "itemcf": "关注过相似图书的读者也对这本书感兴趣。",
        "popular": "这本书因借阅热度入选。",
        "catalog": "",
    }
    return prefixes[basis] + reason.strip()


def select(hits: Sequence[Recommendation], pool: Sequence[Candidate], response: dict, k: int) -> BookList:
    """候选编号无效时整批回退。理由不合格的条目不提升，空位按原排名补齐。"""
    limit = min(k, len(hits))
    fallback = local_list(hits, limit, "invalid_response")
    if not isinstance(response, dict) or set(response) != {"items"}:
        return fallback
    raw = response["items"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= min(limit, len(pool)):
        return fallback

    seen, chosen = set(), []
    for item in raw:
        rank = item.get("id") if isinstance(item, dict) else None
        if type(rank) is not int or rank in seen or not 1 <= rank <= len(pool):
            return fallback
        seen.add(rank)
        reason = _reason(item, pool[rank - 1])
        if reason:
            chosen.append(Pick(hits[rank - 1], rank, reason, item["basis"]))
    if not chosen:
        return fallback

    accepted = {p.original_rank for p in chosen}
    for pick in fallback.items:
        if len(chosen) == limit:
            break
        if pick.original_rank not in accepted:
            chosen.append(pick)
    return BookList(tuple(chosen), "reranked" if len(accepted) == limit else "partial")

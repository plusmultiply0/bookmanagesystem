"""显式启用的第二轮排序。一次请求只处理一个读者的一小批候选。"""
from collections.abc import Mapping

from pydantic import Field, ValidationError

from prompts.recommendation import candidates, messages
from recommendation.engine import Recommender
from recommendation.profile import Book
from recommendation.selection import BookList, local_list, select
from services.llm_service import LLMService, LLMUnavailable
from services.rag_config import RagConfig


class RerankConfig(RagConfig):
    # 调用方仍须逐次选择 use_llm=True，开关仅用于统一停用推荐模型。
    recommend_llm_enabled: bool = True
    recommend_llm_candidates: int = Field(default=20, ge=2, le=40)
    recommend_llm_timeout: float = Field(default=12, gt=0, le=60, allow_inf_nan=False)


def personalized_list(model: Recommender, uid: str, available: set[str], books: Mapping[str, Book],
                      *, k: int = 10, offset: int = 0, use_llm: bool = False,
                      config: RerankConfig | None = None) -> BookList:
    """先生成完整的本地候选。模型不参与权限、库存、历史借阅过滤和书目信息查询。"""
    if k < 1 or offset < 0:
        raise ValueError("推荐数量必须为正数且偏移量不能为负")
    status = "local"
    if use_llm:
        if model.profiles[uid].cold_start:
            status = "cold_start"
        else:
            try:
                config = config or RerankConfig.from_env()
                if not config.recommend_llm_enabled or not config.rag_enabled:
                    status = "disabled"
                elif not config.can_generate:
                    status = "missing_key"
                else:
                    status = "ready"
            except ValidationError:
                status = "invalid_config"

    depth = config.recommend_llm_candidates if status == "ready" else 0
    hits = model.recommend(uid, available.intersection(books), k=offset + max(depth, k))[offset:]
    if status != "ready":
        return local_list(hits, k, status)
    if len(hits) < 2:
        return local_list(hits, k, "insufficient_candidates")

    pool = candidates(hits[:depth], books, model.profiles[uid])
    client_config = config.model_copy(update={
        "llm_temperature": 0.0,
        "llm_timeout": min(config.llm_timeout, config.recommend_llm_timeout),
    })
    try:
        response = LLMService(client_config).generate(messages(pool, min(k, len(pool))))
    except LLMUnavailable as exc:
        return local_list(hits, k, "timeout" if exc.args == ("timeout",) else "unavailable")
    except RecursionError:
        # 防止供应商返回过深的 JSON 结构导致解码中断。
        return local_list(hits, k, "invalid_response")
    return select(hits, pool, response, k)

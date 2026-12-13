from pydantic import BaseModel, ConfigDict, Field

from schemas.book import BookResponse


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=500, description="馆藏问题或阅读偏好")
    top_k: int | None = Field(default=None, ge=1, le=10, strict=True, description="最大来源数量")


class AskResponse(BaseModel):
    answer: str
    sources: list[BookResponse]
    fallback: bool = False


class Recommendation(BaseModel):
    """模型仅负责选择候选编号、说明理由和摘录证据。"""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    bid: int = Field(gt=0)
    reason: str = Field(min_length=1, max_length=180)
    evidence: str = Field(min_length=4, max_length=80)

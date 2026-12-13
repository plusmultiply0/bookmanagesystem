from pydantic import BaseModel, ConfigDict, Field

from schemas.book import BookResponse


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

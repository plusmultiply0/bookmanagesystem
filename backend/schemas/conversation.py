from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from schemas.rag import AskRequest, AskResponse


class ChatRequest(AskRequest):
    conversation_id: str | None = Field(default=None, min_length=1, max_length=100)
    conversation_version: int | None = Field(default=None, ge=0, strict=True)
    regenerate_id: str | None = Field(default=None, min_length=1, max_length=100)


class Turn(AskResponse):
    request_id: str = Field(default_factory=lambda: uuid4().hex)
    question: str
    # 保存本轮完成后的指代状态，重新生成时可退回上一轮。
    topic: str = ""
    reference_ids: list[int] = Field(default_factory=list)
    focus_id: int | None = None


class History(BaseModel):
    conversation_id: str
    turns: list[Turn]


class ConversationSummary(BaseModel):
    conversation_id: str
    title: str
    updated_at: str
    version: int


class ConversationPage(History, ConversationSummary):
    next_before: int | None = None


class ConversationList(BaseModel):
    items: list[ConversationSummary]
    page: int
    has_more: bool
    title_max_length: int


class ConversationTitle(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=100)

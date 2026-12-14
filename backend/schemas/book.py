from enum import Enum

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class SearchField(str, Enum):
    NAME = "name"
    AUTHOR = "author"
    ISBN = "isbn"
    TYPE = "type"
    PUBLISHER = "publisher"


class BookResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: int = Field(validation_alias=AliasChoices("bid", "key"))
    name: str | None
    author: str | None
    publish: str | None
    isbn: str | None
    price: str | None
    number: int | None
    type: str | None
    intro: str | None
    pubdate: str | None


class SemanticBookResponse(BookResponse):
    score: float = Field(ge=-1, le=1, description="与查询的余弦相似度")

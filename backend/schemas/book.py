from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class SearchField(str, Enum):
    NAME = "name"
    AUTHOR = "author"
    ISBN = "isbn"
    TYPE = "type"
    PUBLISHER = "publisher"


class BookResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: int = Field(validation_alias="bid")
    name: str | None
    author: str | None
    publish: str | None
    isbn: str | None
    price: str | None
    number: int | None
    type: str | None
    intro: str | None
    pubdate: str | None

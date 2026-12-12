from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.exc import (
    DisconnectionError,
    InterfaceError,
    OperationalError,
    TimeoutError,
)

from schemas.book import BookResponse, SearchField
from services import book_service


router = APIRouter(prefix="/api/books", tags=["图书管理"])


@router.get(
    "/search",
    summary="搜索图书",
    responses={503: {"description": "数据库暂时不可用"}},
)
def search_books(
    q: Annotated[
        str,
        Query(min_length=1, max_length=100, pattern=r"\S", description="搜索关键词"),
    ],
    field: Annotated[
        SearchField,
        Query(description="按书名、作者、ISBN、分类或出版社搜索，默认按书名"),
    ] = SearchField.NAME,
) -> list[BookResponse]:
    try:
        return book_service.search_books(q.strip(), field)
    except (OperationalError, InterfaceError, DisconnectionError, TimeoutError) as error:
        raise HTTPException(status_code=503, detail="数据库暂时不可用，请稍后重试") from error

import logging
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy.exc import (
    DisconnectionError,
    InterfaceError,
    OperationalError,
    SQLAlchemyError,
    TimeoutError,
)

from schemas.book import BookResponse, HybridBookResponse, SearchField, SemanticBookResponse
from schemas.rag import AskRequest, AskResponse
from services import book_service, rag_service
from services.ask_limiter import AskBusy, AskLimiter
from services.redis_backend import get_redis


router = APIRouter(prefix="/api/books", tags=["图书管理"])
logger = logging.getLogger(__name__)
ask_limiter = AskLimiter(backend=get_redis())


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


@router.get(
    "/semantic-search",
    summary="用自然语言检索图书，按余弦相似度降序返回",
    responses={503: {"description": "语义检索或数据库暂时不可用"}},
)
def semantic_search(
    q: Annotated[
        str,
        Query(min_length=1, max_length=200, pattern=r"\S", description="描述想读的图书"),
    ],
    top_k: Annotated[int, Query(ge=1, le=50, description="最多返回的图书数量")] = 10,
) -> list[SemanticBookResponse]:
    try:
        # 语义检索依赖可选。同步路由在线程池内执行，避免模型推理阻塞事件循环。
        from services.semantic_search_service import get_search_service

        return get_search_service().search(q.strip(), top_k)
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="数据库暂时不可用，请稍后重试") from error
    except (ImportError, OSError, ValueError, RuntimeError, AssertionError) as error:
        logger.exception("语义检索不可用")
        raise HTTPException(
            status_code=503, detail="语义搜索暂时不可用，请稍后重试或切换到关键词搜索"
        ) from error


@router.get(
    "/hybrid-search",
    summary="融合中文关键词和语义排名，可选本地重排",
    responses={503: {"description": "混合检索或数据库暂时不可用"}},
)
def hybrid_search(
    q: Annotated[str, Query(min_length=1, max_length=200, pattern=r"\S")],
    top_k: Annotated[int, Query(ge=1, le=50)] = 5,
) -> list[HybridBookResponse]:
    try:
        from services.hybrid_search_service import get_hybrid_service

        return get_hybrid_service().search(q.strip(), top_k)
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="数据库暂时不可用，请稍后重试") from error
    except (ImportError, OSError, ValueError, RuntimeError, AssertionError) as error:
        logger.warning("混合检索异常 (%s)", type(error).__name__)
        raise HTTPException(status_code=503, detail="混合检索暂时不可用，请稍后重试或切换到关键词搜索") from error


@router.post(
    "/ask",
    summary="智能图书问答，返回回答与对应馆藏",
    responses={
        429: {"description": "提问过于频繁或并发已满"},
        503: {"description": "书目或检索服务暂时不可用"},
    },
)
def ask_books(payload: AskRequest, request: Request) -> AskResponse:
    try:
        with ask_limiter.slot(request.client.host if request.client else "unknown"):
            return rag_service.ask(payload.question, payload.top_k)
    except AskBusy as error:
        raise HTTPException(
            status_code=429, detail="问答请求较多，请稍后重试",
            headers={"Retry-After": str(error.retry_after)},
        ) from error
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="数据库暂时不可用，请稍后重试") from error
    except (ImportError, OSError, ValueError, RuntimeError, AssertionError) as error:
        logger.error("问答检索异常 %s", type(error).__name__)
        raise HTTPException(
            status_code=503, detail="馆藏检索暂时不可用，请稍后重试或切换到关键词搜索"
        ) from error

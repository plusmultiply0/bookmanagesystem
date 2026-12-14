"""流式问答、账号历史与访客临时会话。"""

import asyncio
import json
import logging
import re
from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha256
from secrets import token_urlsafe
from uuid import uuid4

from anyio import CancelScope
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import contextmanager_in_threadpool, run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from fastapi.sse import format_sse_event
from flask_jwt_extended import decode_token
from flask_jwt_extended.exceptions import JWTExtendedException
from jwt import PyJWTError
from pydantic import ValidationError

from api import books
from libraryms import app as flask_app
from schemas.conversation import ChatRequest, ConversationList, ConversationSummary, ConversationTitle
from services.ask_limiter import AskBusy
from services.conversation_service import Account, ConversationError
from services.chat_service import ChatService
from services.rag_config import ChatConfig
from services.redis_backend import get_redis
from services.stream_service import stream_turn

router = APIRouter(prefix="/api/books", tags=["多轮问答"])
logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_store():
    try:
        settings = ChatConfig.from_env()
    except ValidationError:
        raise HTTPException(503, "会话配置无效，请联系管理员") from None
    if not settings.chat_enabled:
        raise HTTPException(503, "chat_disabled")
    return ChatService(settings, backend=get_redis())


def _identity(request: Request, create=False):
    header = request.headers.get("authorization")
    if header is not None:
        scheme, _, token = header.partition(" ")
        try:
            if scheme.lower() != "bearer" or not token:
                raise ValueError
            with flask_app.app_context():
                claims = decode_token(token)
                if "account_version" in claims:
                    from libraryms.account_access import session_account
                    if not session_account(claims):
                        raise ValueError
            role, uid = claims["account_role"], claims["account_id"]
            if (claims["type"] != "access" or not claims["sub"] or not claims["jti"]
                    or not claims.get("exp") or role not in ("reader", "admin")
                    or type(uid) is not int or uid <= 0):
                raise ValueError
        except (JWTExtendedException, PyJWTError, KeyError, ValueError, TypeError):
            raise HTTPException(401, "登录已失效，请重新登录") from None
        return Account(role, uid), None

    token = request.headers.get("x-guest-token")
    issued = None
    if token is None and create:
        issued = token = token_urlsafe(32)
    if not token or not re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", token):
        raise HTTPException(401, "访客凭证无效，请新建对话")
    return "guest:" + sha256(token.encode()).hexdigest(), issued


async def reserve_chat(request: Request, payload: ChatRequest):
    store = get_store()
    owner, issued = _identity(request, create=payload.conversation_id is None)
    try:
        host = request.client.host if request.client else "unknown"
        async with contextmanager_in_threadpool(books.ask_limiter.slot(host)):
            async with contextmanager_in_threadpool(store.reserve(owner, payload)) as (history, commit):
                events = _events(payload, history, commit, issued, store.config)
                try:
                    yield events
                finally:
                    # 客户端也可能恰好在发送心跳或正文时断开。
                    with CancelScope(shield=True):
                        await events.aclose()
    except AskBusy as exc:
        raise HTTPException(429, "问答请求较多，请稍后重试",
                            headers={"Retry-After": str(exc.retry_after)}) from None
    except ConversationError as exc:
        raise HTTPException(exc.status, str(exc)) from None


def _event(name, data):
    return format_sse_event(event=name, data_str=json.dumps(jsonable_encoder(data), ensure_ascii=False))


async def _events(payload, history, commit, issued, config):
    request_id = uuid4().hex
    info = {"conversation_id": history.conversation_id, "request_id": request_id,
            "max_rounds": config.chat_max_rounds}
    if issued:
        info["guest_token"] = issued
    yield _event("start", info)
    events = stream_turn(payload, history, request_id, config)
    pending = None
    try:
        while True:
            pending = asyncio.create_task(anext(events))
            while not pending.done():
                ready, _ = await asyncio.wait({pending}, timeout=config.sse_heartbeat_interval)
                if not ready:
                    yield format_sse_event(comment="ping")
            name, data = pending.result()
            pending = None
            if name == "done":
                # 仅对完整回答开启短写事务。提交成功后才能通知前端持久化完成。
                summary = await run_in_threadpool(commit, data)
                result = {"request_id": request_id, "fallback": data.fallback}
                if summary is not None:
                    result["conversation"] = summary
                yield _event("done", result)
                return
            yield _event(name, data)
            if name == "error":
                return
    except ConversationError as exc:
        yield _event("error", {"message": str(exc)})
    except Exception as exc:
        logger.error("问答流异常 request_id=%s type=%s", request_id, type(exc).__name__)
        yield _event("error", {"message": "馆藏问答暂时不可用，本轮未保存，请稍后重试。"})
    finally:
        with CancelScope(shield=True):
            if pending is not None:
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
            await events.aclose()


@router.post("/ask/stream", response_class=StreamingResponse, summary="流式提问或重新生成最后一轮",
             responses={200: {"content": {"text/event-stream": {}}}})
async def stream_ask(events=Depends(reserve_chat)):
    return StreamingResponse(events, media_type="text/event-stream", headers={
        "Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no",
    })


@contextmanager
def _history_errors():
    try:
        yield
    except ConversationError as exc:
        raise HTTPException(exc.status, str(exc)) from None


@router.get("/conversations", summary="按更新时间分页列出当前账号的会话")
def list_chats(request: Request, response: Response, page: int = Query(1, ge=1, le=10000),
               page_size: int | None = Query(None, ge=1, le=100)) -> ConversationList:
    owner, _ = _identity(request)
    store = get_store()
    response.headers["Cache-Control"] = "no-store"
    with _history_errors():
        repo = store.managed(owner)
        repo.prune(owner)
        return repo.list_page(owner, page, page_size or store.config.chat_history_page_size)


@router.post("/conversations", status_code=201, summary="创建账号会话")
def create_chat(request: Request, response: Response,
                payload: ConversationTitle | None = None) -> ConversationSummary:
    owner, _ = _identity(request)
    store = get_store()
    response.headers["Cache-Control"] = "no-store"
    with _history_errors():
        repo = store.managed(owner)
        if payload is None:
            return repo.create(owner)
        if len(payload.title) > store.config.chat_title_max_length:
            raise HTTPException(422, "标题过长")
        return repo.create(owner, payload.title)


@router.patch("/conversations/{conversation_id}", summary="重命名当前账号的会话")
def rename_chat(conversation_id: str, payload: ConversationTitle, request: Request,
                response: Response) -> ConversationSummary:
    owner, _ = _identity(request)
    response.headers["Cache-Control"] = "no-store"
    with _history_errors():
        return get_store().rename(owner, conversation_id, payload.title)


@router.delete("/conversations", status_code=204, summary="清空当前账号的全部历史")
def clear_chats(request: Request):
    owner, _ = _identity(request)
    with _history_errors():
        get_store().clear(owner)
    return Response(status_code=204)


@router.get("/conversations/{conversation_id}", summary="读取当前身份的问答，使用 next_before 向前翻页")
def get_history(conversation_id: str, request: Request, response: Response,
                limit: int | None = Query(None, ge=1, le=100),
                before: int | None = Query(None, ge=1, le=9223372036854775807)):
    owner, _ = _identity(request)
    with _history_errors():
        history = get_store().history(owner, conversation_id, limit, before)
    response.headers["Cache-Control"] = "no-store"
    return history.model_dump(exclude={"turns": {"__all__": {"topic", "focus_id", "reference_ids"}}})


@router.delete("/conversations/{conversation_id}", status_code=204, summary="清空并关闭本次会话")
def clear_history(conversation_id: str, request: Request):
    owner, _ = _identity(request)
    with _history_errors():
        get_store().delete(owner, conversation_id)
    return Response(status_code=204)

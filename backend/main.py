import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from a2wsgi import WSGIMiddleware
from dotenv import load_dotenv
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

# libraryms 在导入时读取 DATABASE_URL 并初始化数据库连接。
load_dotenv(Path(__file__).with_name(".env"))
from libraryms import app as flask_app
from api.books import router as books_router
from api.chat import router as chat_router
from services.redis_backend import get_redis
from services.index_sync import request_sync, stop_sync


@asynccontextmanager
async def lifespan(app):
    # 启动时补齐上次服务退出前未完成的变更。已同步时不会加载模型。
    request_sync(flask_app)
    try:
        yield
    finally:
        await asyncio.to_thread(stop_sync, flask_app)
        await asyncio.to_thread(get_redis().close)


app = FastAPI(title="图书管理系统", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5000",
        "http://127.0.0.1:5000",
    ],
    allow_methods=["GET", "HEAD", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)


@app.get("/api/health", summary="检查服务状态")
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "framework": "FastAPI",
        "message": "图书管理系统运行正常",
    }


@app.get("/api/health/redis", summary="检查 Redis 可用性和本地降级状态",
         responses={503: {"description": "Redis 不可用或配置错误"}})
def redis_health(response: Response):
    result = get_redis().health()
    response.headers["Cache-Control"] = "no-store"
    if result["status"] in ("degraded", "invalid_config"):
        response.status_code = 503
    return result


app.include_router(books_router)
app.include_router(chat_router)

# 根路径会匹配所有剩余请求，新的 FastAPI 路由需在此之前注册。
app.mount("/", WSGIMiddleware(flask_app))

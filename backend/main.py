import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from a2wsgi import WSGIMiddleware
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# libraryms 在导入时读取 DATABASE_URL 并初始化数据库连接。
load_dotenv(Path(__file__).with_name(".env"))
from libraryms import app as flask_app
from api.books import router as books_router
from api.chat import router as chat_router
from services.redis_backend import get_redis


@asynccontextmanager
async def lifespan(app):
    try:
        yield
    finally:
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


app.include_router(books_router)
app.include_router(chat_router)

# 根路径会匹配所有剩余请求，新的 FastAPI 路由需在此之前注册。
app.mount("/", WSGIMiddleware(flask_app))

import os
import secrets

from libraryms import app

# 前端构建会替换带哈希的资源，运行中的服务也要及时读取新版入口。
TEMPLATES_AUTO_RELOAD = True
RECOMMEND_EVENTS_ENABLED = os.getenv("RECOMMEND_EVENTS_ENABLED", "true").lower() in {"1", "true", "yes", "on"}

SQLALCHEMY_DATABASE_URI=os.getenv('DATABASE_URL')

# 独立 SQLite 演示库和测试库默认不写正式索引。
_sync_default = "false" if (SQLALCHEMY_DATABASE_URI or "").startswith("sqlite") else os.getenv("HYBRID_SEARCH_ENABLED", "false")
INDEX_AUTO_SYNC = os.getenv("INDEX_AUTO_SYNC", _sync_default).strip().lower() in {"1", "true", "yes", "on"}

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or secrets.token_urlsafe(48)

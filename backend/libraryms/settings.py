import os
import secrets

from libraryms import app

# 前端构建会替换带哈希的资源，运行中的服务也要及时读取新版入口。
TEMPLATES_AUTO_RELOAD = True

SQLALCHEMY_DATABASE_URI=os.getenv('DATABASE_URL')

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or secrets.token_urlsafe(48)

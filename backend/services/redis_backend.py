"""单进程复用的同步 Redis 连接池。异步路由在线程池内调用。"""

import logging
from functools import lru_cache
from hashlib import sha256
from time import monotonic

import redis
from pydantic import Field, SecretStr, ValidationError
from redis.backoff import NoBackoff
from redis.retry import Retry

from services.rag_config import EnvConfig

logger = logging.getLogger(__name__)


class RedisConfig(EnvConfig):
    redis_enabled: bool = False
    redis_host: str = Field(default="127.0.0.1", min_length=1)
    redis_port: int = Field(default=6379, ge=1, le=65535)
    redis_db: int = Field(default=0, ge=0, le=65535)
    redis_password: SecretStr = Field(default=SecretStr(""), repr=False)
    redis_max_connections: int = Field(default=20, ge=1, le=1000)
    redis_socket_timeout: float = Field(default=5, gt=0, le=30)
    redis_cache_ttl: int = Field(default=600, ge=1, le=86400)
    redis_session_ttl: int = Field(default=1800, ge=1, le=86400)
    redis_key_prefix: str = Field(default="bookms:v1", pattern=r"^[A-Za-z0-9:_-]{1,80}$")
    redis_lease_ttl: int = Field(default=60, ge=3, le=900)


class RedisUnavailable(Exception):
    """不将连接信息、用户输入或凭据透传到 API。"""


class RedisBackend:
    def __init__(self, config: RedisConfig, *, invalid=False):
        self.config = config
        self.enabled = config.redis_enabled
        self.invalid = invalid
        self._retry_at = 0
        self.client = None
        if self.enabled:
            pool = redis.ConnectionPool(
                host=config.redis_host, port=config.redis_port, db=config.redis_db,
                password=config.redis_password.get_secret_value() or None,
                max_connections=config.redis_max_connections, decode_responses=True,
                socket_timeout=config.redis_socket_timeout,
                socket_connect_timeout=min(1, config.redis_socket_timeout),
                retry=Retry(NoBackoff(), 0), protocol=2, health_check_interval=30,
            )
            self.client = redis.Redis(connection_pool=pool)

    def key(self, category: str, *parts) -> str:
        base = f"{self.config.redis_key_prefix}:{category}"
        if not parts:
            return base
        digest = sha256(repr(parts).encode()).hexdigest()
        return f"{base}:{digest}"

    @property
    def cooling_down(self):
        return monotonic() < self._retry_at

    def health(self):
        if self.invalid:
            return {"status": "invalid_config", "mode": "local"}
        if not self.enabled:
            return {"status": "disabled", "mode": "local"}
        started = monotonic()
        try:
            if self.call("ping"):
                return {"status": "ok", "mode": "redis", "latency_ms": round((monotonic() - started) * 1000, 2)}
        except RedisUnavailable:
            pass
        return {"status": "degraded", "mode": "local"}

    def call(self, command, *args, **kwargs):
        if not self.enabled or self.cooling_down:
            raise RedisUnavailable()
        try:
            return getattr(self.client, command)(*args, **kwargs)
        except (redis.RedisError, OSError, UnicodeError) as error:
            if monotonic() >= self._retry_at:
                logger.warning("Redis 暂时不可用 (%s)", type(error).__name__)
            self._retry_at = monotonic() + 5
            raise RedisUnavailable() from None

    def close(self):
        if self.client is not None:
            self.client.close()
            self.client.connection_pool.disconnect()


@lru_cache(maxsize=1)
def get_redis() -> RedisBackend:
    try:
        return RedisBackend(RedisConfig.from_env())
    except ValidationError:
        logger.warning("Redis 配置无效，使用本地模式")
        return RedisBackend(RedisConfig(), invalid=True)

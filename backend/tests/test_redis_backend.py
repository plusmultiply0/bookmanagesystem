import os
from unittest import TestCase
from unittest.mock import patch

from redis_fixture import LiveRedis
from services.redis_backend import RedisBackend, RedisConfig, RedisUnavailable, get_redis


class PoolTests(TestCase):
    def test_disabled_and_validation(self):
        backend = RedisBackend(RedisConfig())
        self.assertIsNone(backend.client)
        with self.assertRaises(RedisUnavailable):
            backend.call("ping")
        for key in ("redis_max_connections", "redis_cache_ttl", "redis_port", "redis_session_ttl"):
            with self.assertRaises(ValueError):
                RedisConfig(**{key: 0})

    def test_pool_reuse_and_secret_handling(self):
        with patch.dict(os.environ, REDIS_ENABLED="true", REDIS_PASSWORD="test-only",
                        REDIS_MAX_CONNECTIONS="7", clear=True):
            get_redis.cache_clear()
            self.addCleanup(get_redis.cache_clear)
            backend = get_redis()
            self.addCleanup(backend.close)
            self.assertIs(backend, get_redis())
            self.assertEqual(backend.client.connection_pool.max_connections, 7)
            self.assertNotIn("test-only", repr(backend.config))
            self.assertNotIn("private", backend.key("guest", "private"))


class RealPool(LiveRedis):
    def test_pool_and_namespace(self):
        self.assertTrue(self.first.call("ping"))
        key = self.first.key("test", "中文")
        self.first.call("set", key, "成功", ex=15)
        self.assertEqual(self.second.call("get", key), "成功")
        self.first.close()
        self.assertTrue(self.first.call("ping"))

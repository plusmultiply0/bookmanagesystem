"""显式选择的回环 Redis 测试，所有键使用独立前缀。"""

import os
from unittest import TestCase
from uuid import uuid4

from services.redis_backend import RedisBackend, RedisConfig


class LiveRedis(TestCase):
    def setUp(self):
        if os.getenv("RUN_REDIS_TESTS") != "1":
            self.skipTest("需要 RUN_REDIS_TESTS=1 和本地 Redis")
        super().setUp()
        self.prefix = "bookms-test:" + uuid4().hex
        config = RedisConfig(redis_enabled=True, redis_key_prefix=self.prefix,
                             redis_port=int(os.getenv("REDIS_TEST_PORT", "6379")),
                             redis_password=os.getenv("REDIS_TEST_PASSWORD", ""),
                             redis_cache_ttl=30, redis_session_ttl=30, redis_lease_ttl=3)
        self.first, self.second = RedisBackend(config), RedisBackend(config)
        self.addCleanup(self.first.close)
        self.addCleanup(self.second.close)
        self.addCleanup(self.clean)

    def clean(self):
        client = self.first.client
        keys = list(client.scan_iter(match=self.prefix + ":*"))
        if keys:
            client.unlink(*keys)

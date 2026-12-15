import unittest
from unittest.mock import Mock

from redis_fixture import LiveRedis
from services.recommendation_cache import Shelf, ShelfCache, ShelfItem
from services.redis_backend import RedisBackend, RedisConfig, RedisUnavailable


def shelf(status="local"):
    item = ShelfItem(key=12, reason="兴趣匹配", reason_source="local" if status == "local" else "llm")
    return Shelf(items=[item], cold_start=False, rerank_status=status)


class CacheTests(unittest.TestCase):
    def test_scoped_keys_and_order_independent_pool(self):
        cache = ShelfCache(RedisBackend(RedisConfig()))
        args = [("reader", 31, "private-version"), "stamp", [12, 4], 6, 0, "local"]
        key = cache.key(*args)
        self.assertNotIn("private-version", key)
        self.assertEqual(key, cache.key(*args[:2], [4, 12], *args[3:]))
        for i, value in enumerate([("reader", 32, "private-version"), "next", [12], 3, 1, "ai"]):
            changed = args.copy()
            changed[i] = value
            self.assertNotEqual(key, cache.key(*changed))

    def test_malformed_stale_or_unavailable(self):
        db = Mock(config=RedisConfig())
        cache = ShelfCache(db)
        duplicate = shelf()
        duplicate.items.extend(duplicate.items)
        for raw in ("bad", "{}", duplicate.model_dump_json(), shelf("reranked").model_dump_json()):
            db.call.return_value = raw
            self.assertIsNone(cache.read("key", {12}, 6, False))
        db.call.return_value = shelf().model_dump_json()
        self.assertIsNone(cache.read("key", {11}, 6, False))
        self.assertIsNone(cache.read("key", {12}, 6, True))
        db.call.side_effect = RedisUnavailable()
        cache.write("key", shelf())
        self.assertIsNone(cache.read("key", {12}, 6, False))


class LiveShelfTests(LiveRedis):
    def test_shared_results_expire_and_errors_do_not_poison_cache(self):
        left, right = ShelfCache(self.first), ShelfCache(self.second)
        key = left.key(("reader", 1, "v1"), "v", {12}, 6, 0, "ai")
        left.write(key, shelf("timeout"))
        self.assertFalse(self.second.call("exists", key))
        left.write(key, shelf("partial"))
        self.assertEqual(right.read(key, {12}, 6, True), shelf("partial"))
        self.assertTrue(0 < self.second.call("ttl", key) <= 30)
        self.assertIsNone(right.read(key, set(), 6, True))

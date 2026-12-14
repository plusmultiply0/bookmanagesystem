from unittest.mock import patch

from redis_fixture import LiveRedis
from services.ask_limiter import AskBusy, AskLimiter
from services.redis_backend import RedisUnavailable


class LimiterTests(LiveRedis):
    def test_shared_window_and_concurrency(self):
        a, b = [AskLimiter(per_minute=2, concurrency=1, backend=db) for db in (self.first, self.second)]
        with a.slot("client"):
            with self.assertRaises(AskBusy), b.slot("other"):
                self.fail()
        with self.assertRaisesRegex(ValueError, "abort"), b.slot("client"):
            raise ValueError("abort")
        with self.assertRaises(AskBusy) as busy, a.slot("client"):
            self.fail()
        self.assertGreater(busy.exception.retry_after, 0)
        with b.slot("other"):
            self.assertEqual(self.first.call("zcard", self.first.key("active")), 1)
        self.assertFalse(self.first.call("exists", self.first.key("active")))

    def test_expired_leases_and_old_requests_do_not_block(self):
        db = self.first
        db.call("zadd", db.key("active"), {"lost-worker": 1})
        db.call("zadd", db.key("requests", "x"), {"old": 1})
        with AskLimiter(per_minute=1, concurrency=1, backend=db).slot("x"):
            self.assertEqual(db.call("zcard", db.key("active")), 1)
            self.assertGreater(db.call("ttl", db.key("requests", "x")), 0)

    def test_outage_uses_process_budget(self):
        limiter = AskLimiter(per_minute=1, backend=self.first)
        with patch.object(self.first, "call", side_effect=RedisUnavailable):
            with limiter.slot("x"):
                pass
            with self.assertRaises(AskBusy), limiter.slot("x"):
                self.fail()

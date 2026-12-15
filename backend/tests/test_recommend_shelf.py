import unittest
from unittest.mock import patch

import test_loans
from services.redis_backend import RedisBackend, RedisConfig, RedisUnavailable


URL = "/api/recommendations"


class ShelfFixture(unittest.TestCase):
    def setUp(self):
        flow = self.flow = test_loans.LoanTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        flow.clients()
        flow.book.type = "技术"
        for i in range(2, 15):
            flow.db.session.add(flow.m.bookitem(name=f"算法{i}", isbn=str(i).zfill(3), type="技术",
                                                number=2, author="甲", intro="测试简介"))
        flow.db.session.commit()
        self.cache = {}
        self.redis = RedisBackend(RedisConfig())
        def command(verb, key, *args, **kwargs):
            if verb == "get":
                return self.cache.get(key)
            self.assertEqual(verb, "set")
            self.cache[key] = args[0]
        self.redis.call = command
        for target, result in (("libraryms.recommendation_model._index", (None, None)),
                               ("libraryms.recommendation_shelf.get_redis", self.redis)):
            mock = patch(target, return_value=result)
            mock.start()
            self.addCleanup(mock.stop)

    def get(self, suffix=""):
        return self.flow.client.get(URL + suffix, headers=self.flow.reader)


class ShelfTests(ShelfFixture):
    def test_identity_validation_and_private_payload(self):
        flow = self.flow
        self.assertEqual(flow.client.get(URL).status_code, 401)
        self.assertEqual(flow.client.get(URL, headers=flow.staff).status_code, 403)
        for args in ("?username=a", "?reader_id=4", "?limit=0", "?limit=11", "?batch=-1",
                     "?limit=2&limit=3", "?llm=true"):
            self.assertEqual(self.get(args).status_code, 400)
        response = self.get()
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertTrue(response.json["cold_start"])
        self.assertEqual(len(response.json["items"]), 6)
        first = response.json["items"][0]
        self.assertEqual((first["key"], first["isbn"], first["number"]), (flow.book.bid, "001", 3))
        self.assertTrue(first["reason"])
        self.assertNotIn(flow.user.username, str(response.json))

    def test_pages_redis_and_live_inventory(self):
        first = self.get().json
        ids = {b["key"] for b in first["items"]}
        with patch("libraryms.recommendation_shelf._rank", side_effect=AssertionError):
            self.flow.book.number = 1
            self.flow.db.session.commit()
            self.assertEqual(self.get().json["items"][0]["number"], 1)
        second = self.get("?batch=1").json
        self.assertFalse(ids.intersection(b["key"] for b in second["items"]))
        self.assertEqual(self.get("?batch=2").json["next_batch"], 0)
        self.flow.book.number = 0
        self.flow.db.session.commit()
        self.assertNotIn("001", [b["isbn"] for b in self.get().json["items"]])
        self.assertNotIn("测试简介", str(self.cache))

    def test_cache_isolation_borrow_and_redis_outage(self):
        flow = self.flow
        self.get()
        other = flow.m.normalusr(username="其他读者")
        flow.db.session.add(other)
        flow.db.session.commit()
        other_headers = flow.headers(other)
        self.assertEqual(flow.client.get(URL, headers=other_headers).status_code, 200)
        self.assertEqual(len(self.cache), 2)
        self.assertEqual(flow.borrow().status_code, 200)
        updated = self.get().json
        self.assertFalse(updated["cold_start"])
        self.assertNotIn("001", [b["isbn"] for b in updated["items"]])
        with patch.object(self.redis, "call", side_effect=RedisUnavailable()):
            other_list = flow.client.get(URL, headers=other_headers).json
            self.assertTrue(other_list["cold_start"])
            self.assertEqual(other_list["items"][0]["isbn"], "001")

import os
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

import test_loans
from recommendation.signals import DAY_MS


URL = "/api/recommendations/profile"


class ProfileAPITests(unittest.TestCase):
    def setUp(self):
        flow = self.flow = test_loans.LoanTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        flow.clients()
        flow.book.author = "甲"
        flow.book.type = "文学"
        flow.db.session.commit()
        from libraryms.recommendation_events import ReaderEvent
        self.events = ReaderEvent

    def get(self):
        return self.flow.client.get(URL, headers=self.flow.reader)

    def test_identity_and_expired_session(self):
        from libraryms.account_security import AccountSecurity
        flow = self.flow
        self.assertEqual(flow.client.get(URL).status_code, 401)
        self.assertEqual(flow.client.get(URL, headers=flow.staff).status_code, 403)
        self.assertEqual(flow.client.get(URL + "?reader_id=2", headers=flow.reader).status_code, 400)
        state = flow.db.session.get(AccountSecurity, ("reader", flow.user.nid))
        state.version = "changed"
        flow.db.session.commit()
        self.assertEqual(self.get().status_code, 401)

    def test_disjoint_histories_and_private_aggregate(self):
        flow = self.flow
        other = flow.m.normalusr(username="其他读者")
        flow.db.session.add(other)
        flow.db.session.commit()
        other_headers = flow.headers(other)
        self.assertTrue(self.get().json["cold_start"])
        self.assertEqual(flow.borrow().status_code, 200)
        sid = uuid4().hex
        for _ in range(2):
            result = flow.post("/api/recommendations/events", action="view", source="hybrid",
                               book_ids=[flow.book.bid], session_id=sid, event_id=uuid4().hex)
            self.assertEqual(result.status_code, 204)
        now = time.time_ns() // 1_000_000
        for row in self.events.query.all():
            row.timestamp_ms = now - DAY_MS * (10 if row.action == "borrow" else 1)
        flow.db.session.commit()
        with patch.dict(os.environ, RECOMMEND_RECENT_DAYS="7"):
            response = self.get()
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        data = response.json
        self.assertFalse(data["cold_start"])
        self.assertEqual(data["history"]["evidence"], {"borrow": 1, "search_click": 1})
        self.assertEqual(data["history"]["book_count"], 1)
        self.assertEqual(data["recent"]["evidence"], {"search_click": 1})
        self.assertEqual(data["recent"]["categories"], [{"name": "文学", "share": 1}])
        self.assertEqual(data["history"]["authors"], [{"name": "甲", "share": 1}])
        for field in ("isbn", "book_scores", "reader_id", "event_id", sid, flow.user.username):
            self.assertNotIn(field, str(data))
        self.assertTrue(flow.client.get(URL, headers=other_headers).json["cold_start"])

    def test_ambiguous_book_and_disabled_profile(self):
        flow = self.flow
        self.assertEqual(flow.borrow().status_code, 200)
        self.events.query.one().timestamp_ms -= DAY_MS
        flow.db.session.add(flow.m.bookitem(isbn="001", type="科幻", number=1))
        flow.db.session.commit()
        self.assertTrue(self.get().json["cold_start"])
        with patch.dict(os.environ, RECOMMEND_HALF_LIFE_DAYS="bad"):
            self.assertEqual(self.get().status_code, 503)
        flow.app.config["RECOMMEND_EVENTS_ENABLED"] = False
        self.assertEqual(self.get().status_code, 503)
        flow.app.config["RECOMMEND_EVENTS_ENABLED"] = True
        self.events.__table__.drop(flow.db.engine)
        self.assertEqual(self.get().status_code, 503)

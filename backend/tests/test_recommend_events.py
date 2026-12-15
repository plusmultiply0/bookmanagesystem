import unittest
from uuid import uuid4

import test_loans


class EventTests(unittest.TestCase):
    def setUp(self):
        flow = self.flow = test_loans.LoanTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        flow.clients()
        from libraryms.recommendation_events import ReaderEvent
        self.events = ReaderEvent
        self.body = dict(action="view", source="keyword", book_ids=[flow.book.bid],
                         session_id=uuid4().hex, event_id=uuid4().hex)

    def post(self, **kwargs):
        return self.flow.post("/api/recommendations/events", **{**self.body, **kwargs})

    def test_identity_and_allowed_actions(self):
        self.assertEqual(self.flow.client.post("/api/recommendations/events", json=self.body).status_code, 401)
        self.assertEqual(self.post(admin=True).status_code, 403)
        for bad in (dict(reader_id=2), dict(query="隐私"), dict(action="borrow"), dict(action="collect"),
                    dict(book_ids=[]), dict(book_ids=[999]), dict(book_ids=[True]), dict(event_id="a"),
                    dict(action="impression", book_ids=[1, 1]), dict(timestamp_ms=7)):
            self.assertEqual(self.post(**bad).status_code, 400)
        self.assertEqual(self.events.query.count(), 0)

    def test_replay_and_session(self):
        for _ in range(2):
            self.assertEqual(self.post().status_code, 204)
        self.assertEqual(self.post(source="semantic").status_code, 409)
        row = self.events.query.one()
        self.assertEqual((row.reader_id, row.isbn), (self.flow.user.nid, "001"))
        for action, ids in [("search", []), ("impression", [self.flow.book.bid])]:
            self.assertEqual(self.post(event_id=uuid4().hex, action=action, book_ids=ids).status_code, 204)
        self.assertEqual(self.events.query.filter_by(action="impression").one().results, ["001"])

    def test_borrow_once_and_rollback(self):
        from unittest.mock import patch
        from libraryms.loan_ledger import LoanError
        with patch("libraryms.loan_service.receipt", side_effect=LoanError("回滚")):
            self.assertEqual(self.flow.borrow().status_code, 409)
        self.assertFalse(self.events.query.count())
        for _ in range(2):
            self.assertEqual(self.flow.borrow().status_code, 200)
        self.assertEqual(self.events.query.one().action, "borrow")
        self.assertEqual(self.flow.book.number, 2)

    def test_shortage_and_invalid_order(self):
        self.flow.book.number = 0
        self.flow.db.session.commit()
        self.assertEqual(self.flow.borrow(borrownum=2).status_code, 400)
        for _ in range(2):
            self.assertEqual(self.flow.borrow().json["code"], "out_of_stock")
        self.assertEqual(self.events.query.one().action, "borrow_rejected")

    def test_collection_state_changes(self):
        def save(**data):
            return self.flow.post("/tocollect", username=self.flow.user.username, **data)
        for _ in range(2):
            self.assertEqual(save(isbn="001", isCollect=False).status_code, 200)
        self.assertEqual(save(isbns=["001", "002"], isCollect=True).status_code, 409)
        removed = save(isbns=["001"], isCollect=True)
        self.assertEqual(save(undoToken=removed.json["undoToken"]).status_code, 200)
        self.assertEqual([e.action for e in self.events.query.order_by(self.events.id)],
                         ["collect", "uncollect", "collect"])

    def test_reader_history_is_separate(self):
        from recommendation.events import reader_history
        self.assertEqual(self.post().status_code, 204)
        self.assertEqual(self.flow.borrow().status_code, 200)
        history, stats = reader_history(self.flow.user.nid)
        self.assertEqual([e.action for e in history], ["search_click", "borrow"])
        self.assertEqual(stats["output"], 2)
        self.assertFalse(reader_history(self.flow.user.nid + 1)[0])

    def test_migration_and_opt_out(self):
        from libraryms.recommendation_events import init_recommendations
        self.events.__table__.drop(self.flow.db.engine)
        self.assertEqual(self.post().status_code, 204)
        for _ in range(2):
            result = self.flow.app.test_cli_runner().invoke(init_recommendations)
            self.assertEqual(result.exit_code, 0, result.output)
        self.flow.app.config["RECOMMEND_EVENTS_ENABLED"] = False
        self.assertEqual(self.post().status_code, 204)
        self.assertEqual(self.events.query.count(), 0)

import unittest
from unittest.mock import patch

import test_loans


class OnlineModelTests(unittest.TestCase):
    def setUp(self):
        flow = self.flow = test_loans.LoanTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        flow.clients()
        from libraryms import recommendation_model
        self.service = recommendation_model
        self.uid = f"reader:{flow.user.nid}"
        self.start = patch.object(self.service, "_index", return_value=(None, None))
        self.start.start()
        self.addCleanup(self.start.stop)
        flow.book.type = "文学"
        flow.db.session.add_all([flow.m.bookitem(name="乙", isbn="002", number=2),
                                 flow.m.bookitem(name="丙", isbn="003", number=0)])
        flow.db.session.commit()

    def test_activity_changes_model_but_stock_and_impressions_do_not(self):
        from libraryms.recommendation_events import event
        flow = self.flow
        initial = self.service.snapshot()
        model = self.service.model_for(initial, self.uid)
        self.assertTrue(model.profiles[self.uid].cold_start)
        flow.book.number = 1
        flow.db.session.add(event(flow.user.nid, "impression", "catalog", results=["001"]))
        flow.db.session.commit()
        self.assertIs(self.service.model_for(self.service.snapshot(), self.uid), model)
        flow.db.session.add(event(flow.user.nid, "view", "keyword", isbn="001"))
        flow.db.session.commit()
        updated = self.service.model_for(self.service.snapshot(), self.uid)
        self.assertEqual(updated.profiles[self.uid].history.evidence, {"search_click": 1})
        self.assertEqual(updated.profiles[self.uid].history.categories, {"文学": 1})
        flow.book.type = "艺术"
        flow.db.session.commit()
        self.assertNotEqual(initial.version, self.service.snapshot().version)
        self.assertEqual(self.service.model_for(self.service.snapshot(), self.uid)
                         .profiles[self.uid].history.categories, {"艺术": 1})

    def test_precapture_loans_filter_and_global_heat_without_profile(self):
        flow = self.flow
        flow.issue()
        flow.db.session.commit()
        state = self.service.snapshot()
        self.assertEqual(self.service.eligible(flow.user, state.books), {"002"})
        model = self.service.model_for(state, self.uid)
        self.assertTrue(model.profiles[self.uid].cold_start)
        self.assertEqual(model.index.popularity["001"], 1)

    def test_disabled_tracking_and_duplicate_isbn(self):
        from libraryms.recommendation_events import event
        flow = self.flow
        flow.db.session.add(event(flow.user.nid, "view", "catalog", isbn="001"))
        flow.db.session.add(flow.m.bookitem(name="另一版本", isbn="002", number=2))
        flow.db.session.commit()
        flow.app.config["RECOMMEND_EVENTS_ENABLED"] = False
        state = self.service.snapshot()
        self.assertEqual(self.service.eligible(flow.user, state.books), {"001"})
        self.assertTrue(self.service.model_for(state, self.uid).profiles[self.uid].cold_start)

import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from pydantic import ValidationError

from recommendation.events import Event, ZONE
from recommendation.signals import ProfileConfig, weighted_signals


END = datetime(2026, 6, 15, tzinfo=ZONE)


def event(eid, action, days=1, code="a", uid="u"):
    when = int((END - timedelta(days=days)).timestamp() * 1000)
    return Event(eid, uid, when, None, action, "library", code)


class SignalTests(unittest.TestCase):
    def test_half_life_and_cutoff(self):
        rows = [event(1, "borrow", 60), event(2, "view", 120), event(3, "collect", 0),
                event(4, "borrow", -1), event(5, "view", uid="other"), event(6, "view", code=None)]
        scores = weighted_signals("u", rows, END.astimezone(timezone.utc), ProfileConfig(recommend_half_life_days=60))
        self.assertEqual([(s.action, s.score) for s in scores], [("view", 0.25), ("borrow", 2.5)])
        with self.assertRaises(ValueError):
            weighted_signals("u", rows, END.replace(tzinfo=None), ProfileConfig())

    def test_only_positive_actions_contribute(self):
        actions = ["search", "impression", "return_approved", "view", "search_click", "borrow_rejected",
                   "borrow", "collect"]
        rows = [event(i, action) for i, action in enumerate(actions)]
        signals = weighted_signals("u", rows, END, ProfileConfig(recommend_half_life_days=None))
        self.assertEqual({s.action: s.score for s in signals},
                         dict(view=1, search_click=1.5, borrow_rejected=2, borrow=5, collect=4))

    def test_unsave_then_restore_at_same_millisecond(self):
        rows = [event(1, "collect", 10), event(2, "borrow", 8), event(3, "uncollect", 2),
                event(4, "collect", 2), event(5, "uncollect", 0)]
        config = ProfileConfig(recommend_half_life_days=2)
        before = weighted_signals("u", rows[:3], END, config)
        self.assertEqual([s.action for s in before], ["borrow"])
        after = weighted_signals("u", reversed(rows), END, config)
        self.assertEqual(after[:-1], before)
        self.assertEqual((after[-1].action, after[-1].age_days, after[-1].score), ("collect", 2, 2))

    def test_default_and_no_decay_override(self):
        self.assertEqual(ProfileConfig().recommend_half_life_days, 365)
        with patch.dict(os.environ, RECOMMEND_HALF_LIFE_DAYS="off"):
            cfg = ProfileConfig.from_env()
            self.assertIsNone(cfg.recommend_half_life_days)
            self.assertEqual(weighted_signals("u", [event(1, "borrow", 365)], END, cfg)[0].score, 5)

    def test_config_validation_and_zero_weight(self):
        with patch.dict(os.environ, RECOMMEND_WEIGHT_VIEW="0", RECOMMEND_WEIGHT_BORROW="6",
                        RECOMMEND_HALF_LIFE_DAYS="1"):
            cfg = ProfileConfig.from_env()
            result = weighted_signals("u", [event(1, "view"), event(2, "borrow")], END, cfg)
            self.assertEqual([s.score for s in result], [3])
        for values in (dict(recommend_half_life_days=0), dict(recommend_recent_days=-1),
                       dict(recommend_weight_borrow=-2), dict(recommend_weight_view="NaN")):
            with self.assertRaises(ValidationError):
                ProfileConfig(**values)

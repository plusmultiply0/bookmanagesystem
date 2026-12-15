from datetime import date, datetime, timedelta
from unittest import TestCase

from recommendation.dataset import Dataset, END, START, TEST, VALIDATION
from recommendation.events import ZONE, clean


def row(i, action, day=START, **changes):
    instant = datetime.combine(day, datetime.min.time(), tzinfo=ZONE)
    return dict(dict(event_id=i, action=action, source="search", session_id="s",
                     user_id="u", isbn="001", timestamp_ms=int(instant.timestamp() * 1000)), **changes)


class DatasetTests(TestCase):
    def test_signals(self):
        events, stats = clean([
            row(1, "search", query="私人搜索", results=["001"]),
            row(2, "impression", results=["001", "001", "missing"]),
            row(4, "view"), row(3, "view"), row(3, "view"), row(5, "view", session_id="t", source="new"),
            row(6, "collect"), row(7, "collect"), row(8, "uncollect"), row(9, "collect"),
            row(10, "borrow_rejected", reason="limit"), row(11, "borrow_rejected", reason="out_of_stock"),
            row(12, "return_request"), row(13, "borrow", user_id="other"), row(14, "view", isbn="999"),
        ], {"001": date.min}, {"u": date.min})
        self.assertEqual([e.action for e in events], ["search", "impression", "search_click", "view",
                                                      "collect", "uncollect", "collect", "borrow_rejected"])
        self.assertEqual(events[1].results, ("001",))
        self.assertEqual(events[2].event_id, 3)
        self.assertNotIn("私人搜索", repr(events))
        self.assertEqual(stats["duplicate"], 1)
        self.assertEqual(stats["invalid_user"], 1)
        self.assertEqual(stats["invalid_book"], 1)

    def test_midnight_is_in_next_window(self):
        days = [START, VALIDATION - timedelta(days=1), VALIDATION, TEST, END - timedelta(days=1)]
        events, stats = clean([row(i, "borrow", d) for i, d in enumerate(days)],
                              {"001": START}, {"u": START})
        batch = Dataset("demo", {}, {"u": START, "cold": TEST}, events, stats)
        self.assertEqual({k: [e.event_id for e in v] for k, v in batch.partitions().items()},
                         {"train": [0, 1], "validation": [2], "test": [3, 4]})
        self.assertEqual(batch.summary()["inactive"], 1)

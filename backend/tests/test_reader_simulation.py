from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.reader_simulation.__main__ import generate, read, verify
from scripts.reader_simulation.audit import replay
from scripts.reader_simulation.inputs import (CUTOFF, ZONE, due_date, overdue, prepare_catalog,
                                               prepare_users, publication)
from scripts.reader_simulation.simulation import Simulation

SEED = 20261214
CODE = "9780306406157"


def records(n=60):
    for i in range(n):
        prefix = f"97800000{i:04d}"
        check = -sum(int(c) * (1 if j % 2 == 0 else 3) for j, c in enumerate(prefix)) % 10
        yield dict(isbn=prefix + str(check), name=f"春日{i}", type=["文学", "历史", "编程"][i % 3],
                   pubdate="2018-6", number=2, author="作者", publish="东风出版社",
                   private_marker="never-export")


class SimulationTests(unittest.TestCase):
    def test_publication_and_loan_dates(self):
        self.assertEqual(publication("2024-2"), date(2024, 2, 29))
        self.assertEqual(publication("2023"), date(2023, 12, 31))
        self.assertEqual(publication("2018-2-1"), date(2018, 2, 1))
        self.assertEqual(due_date(date(2024, 1, 31)), date(2024, 2, 29))
        self.assertEqual(due_date(date(2026, 1, 31)), date(2026, 2, 28))
        self.assertEqual(due_date(date(2025, 12, 31)), date(2026, 1, 31))
        self.assertFalse(overdue(CUTOFF - timedelta(days=31, hours=11), CUTOFF))
        self.assertTrue(overdue(CUTOFF - timedelta(days=31, hours=12), CUTOFF))

    def test_reader_groups_and_cold_start(self):
        books = prepare_catalog(records(100), SEED)
        users = prepare_users(books, SEED)
        self.assertEqual(len(users), 100)
        self.assertEqual(sorted(Counter(u["group"] for u in users.values()).values()),
                         [10, 15, 15, 20, 20, 20])
        self.assertEqual(Counter(u["activity"] for u in users.values()),
                         {"普通": 60, "活跃": 15, "低频": 20, "冷启动": 5})
        self.assertEqual(sum(b["cold"] for b in books.values()), 42)
        self.assertTrue(all(not b["cold"] or b["available_on"] == "2026-12-14" for b in books.values()))
        self.assertNotEqual(users, prepare_users(books, SEED + 1))

    def test_full_cohort_retains_first_profiles_and_proportions(self):
        books = prepare_catalog(records(100), SEED)
        users = prepare_users(books, SEED, stage=2)
        self.assertEqual(len(users), 500)
        self.assertEqual(list(users.values())[:100], list(prepare_users(books, SEED).values()))
        self.assertEqual(Counter(u["activity"] for u in users.values()),
                         {"普通": 300, "活跃": 75, "低频": 100, "冷启动": 25})
        self.assertEqual(sorted(Counter(u["group"] for u in users.values()).values()),
                         [50, 75, 75, 100, 100, 100])

    def test_duplicate_and_invalid_catalog(self):
        rows = list(records())
        for change in (dict(number=-1), dict(isbn=""), dict(name=rows[1]["name"]),
                       dict(pubdate="2027-01"), dict(isbn=rows[1]["isbn"])):
            with self.subTest(field=list(change)):
                with self.assertRaises(ValueError):
                    prepare_catalog([dict(rows[0], **change), *rows[1:]], SEED)

    def test_files_are_reproducible_and_detect_corruption(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            result = generate(list(records()), output, SEED)
            self.assertEqual(result, verify(output))
            self.assertEqual(result["unexposed"], 42)
            self.assertEqual(result["inactive_users"], 5)
            self.assertEqual(len(result["periods"]), 24)
            self.assertEqual(sum(m["borrows"] for m in result["periods"]), result["actions"]["borrow"])
            self.assertEqual(len(read(output / "loans.json")), result["actions"]["borrow"])
            files = {f.name: f.read_bytes() for f in output.iterdir()}
            with self.assertRaisesRegex(ValueError, "阶段"):
                verify(output, expected_stage=2)
            with self.assertRaisesRegex(ValueError, "其他阶段"):
                generate(list(records()), output, SEED, stage=2)
            self.assertNotIn(b"never-export", files["catalog.json"])
            generate(list(reversed(list(records()))), output, SEED)
            self.assertEqual(files, {f.name: f.read_bytes() for f in output.iterdir()})
            (output / "events.jsonl").write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "清单"):
                verify(output)

    def test_stock_is_only_released_after_approval(self):
        books = {CODE: {"number": 1, "available_on": "2024-12-15",
                        "published_on": "2020-01-01", "cold": False}}
        users = {uid: {"registered_on": "2025-01-01", "activity": "普通"} for uid in ("a", "b")}
        sim = Simulation(books, {}, SEED, "test")
        start = datetime(2025, 1, 31, 14, tzinfo=ZONE)

        def attempt(user, when):
            sim.emit(when, user, user, "category", "impression", results=[CODE])
            sim.emit(when, user, user, "category", "view", isbn=CODE)
            sim.borrow(when, user, user, "category", CODE)

        attempt("a", start)
        loan = sim.events[-1]["loan_id"]
        when = start + timedelta(days=7)
        sim.request_return(when, "a", CODE, loan)
        attempt("b", when)
        self.assertEqual(sim.events[-1]["reason"], "out_of_stock")
        loans, state = replay(books, users, sim.events, "test")
        self.assertEqual((loans[0]["status"], state["available"][CODE]), ("pending", 0))
        sim.approve_return(when + timedelta(hours=1), "a", CODE, loan)
        loans, state = replay(books, users, sim.events, "test")
        self.assertEqual((loans[0]["status"], state["available"][CODE]), ("returned", 1))
        sim.events[-1]["remaining"] = 2
        with self.assertRaisesRegex(ValueError, "库存"):
            replay(books, users, sim.events, "test")

    def test_impossible_exposure_and_registration_are_rejected(self):
        books = prepare_catalog(records(), SEED)
        users = prepare_users(books, SEED)
        sim = Simulation(books, users, SEED, "test")
        events = sim.run()
        first = next(e for e in events if e["action"] == "impression")
        user = users[first["user_id"]]
        user["registered_on"] = "2026-12-14"
        with self.assertRaisesRegex(ValueError, "注册"):
            replay(books, users, events, "test")
        user["registered_on"] = "2024-12-15"
        books[first["results"][0]]["available_on"] = "2026-12-14"
        with self.assertRaisesRegex(ValueError, "尚未出版"):
            replay(books, users, events, "test")

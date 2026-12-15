from collections import Counter
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from flask import Flask
from sqlalchemy import text

from scripts.reader_simulation.__main__ import generate, load_verified, read
from scripts.reader_simulation.demo import create_app, snapshot
from tests.test_reader_simulation import SEED, records


class ReaderDemoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        catalog = [dict(b, price="12.00", intro="简介") for b in records()]
        cls.summary = generate(catalog, cls.folder, SEED)
        cls.demo = create_app(cls.folder, catalog=catalog)
        cls.demo.testing = True

    def setUp(self):
        self.client = self.demo.test_client()

    def test_current_state_and_boards(self):
        state = read(self.folder / "state.json")
        loans = read(self.folder / "loans.json")
        books = self.client.get("/bookdata").json
        self.assertEqual({b["isbn"]: b["number"] for b in books}, state["available"])
        for url, records in [("/hotborrowdata", loans), ("/hotcollectdata", state["collections"])]:
            totals = Counter(r["isbn"] for r in records)
            board = self.client.get(url).json
            self.assertEqual([b["value"] for b in board], sorted(totals.values(), reverse=True)[:10])
            self.assertTrue(all(totals[b["isbn"]] == b["value"] for b in board))
        active = self.client.get("/usrborrowlistdata").json
        self.assertEqual(sum(r["returnnum"] for r in active), self.summary["loan_status"]["pending"])
        self.assertEqual(sum(r["borrownum"] for r in active), self.summary["loan_status"]["open"])
        self.assertEqual(len(self.client.get("/usrborrowdata").json), len(loans))

    def test_demo_does_not_expose_writes(self):
        for endpoint in ("/login", "/toborrow", "/toreturn", "/tocollect", "/toeditbook"):
            self.assertIn(self.client.post(endpoint, json={}).status_code, (404, 405))
        self.assertIn("只读演示", self.client.get("/preview/hotRanking").text)
        self.assertIn("详情浏览", self.client.get("/demo/report").text)
        self.assertEqual(self.client.get("/demo/readers?user=unknown").status_code, 404)
        for tab in ("saved", "events", "loans"):
            self.assertIn("模拟读者档案", self.client.get("/demo/readers?tab=" + tab).text)
        cold = next(u for u in read(self.folder / "users.json") if u["activity"] == "冷启动")
        self.assertIn("暂无借阅记录", self.client.get("/demo/readers?user=" + cold["user_id"]).text)
        self.assertEqual(len(self.client.get("/api/books/search?field=type&q=历史").json), 20)

    def test_copy_contains_only_simulated_readers_and_all_events(self):
        path = self.folder / "demo.sqlite3"
        snapshot(self.demo, path)
        with self.assertRaises(FileExistsError):
            snapshot(self.demo, path)
        connection = sqlite3.connect(path)
        self.addCleanup(connection.close)
        def count(table):
            return connection.execute("SELECT count(*) FROM " + table).fetchone()[0]
        self.assertEqual(count("normalusr"), 100)
        self.assertEqual(count("adminusr"), 0)
        self.assertEqual(count("sim_event"), self.summary["events"])
        self.assertEqual(count("book_default_record"), self.summary["actions"]["borrow"])


class ReaderBuildTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import app, db
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.app = Flask(__name__)
        cls.app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        db.init_app(cls.app)
        cls.app.cli.add_command(app.cli.commands["build"])
        cls.catalog = [{k: v for k, v in row.items() if k != "private_marker"} for row in records()]
        generate(cls.catalog, cls.root / "stage2", SEED, stage=2)
        cls.batch = load_verified(cls.root / "stage2", expected_stage=2)

    def setUp(self):
        from libraryms import book_seed, db
        from libraryms.models import bookitem
        ctx = self.app.app_context()
        ctx.push()
        self.addCleanup(ctx.pop)
        db.create_all()
        self.addCleanup(db.drop_all)
        db.session.execute(bookitem.__table__.insert(), self.catalog)
        db.session.commit()
        self.db = db
        self.books = bookitem
        self.runner = self.app.test_cli_runner()
        # 批次已完整生成并校验，复用校验结果以避免每个事务测试都重放十万条事件。
        for setting in (patch.object(book_seed, "BOOKS_FILE", self.root / "absent.json"),
                        patch("scripts.reader_simulation.__main__.OUTPUT_ROOT", self.root),
                        patch("scripts.reader_simulation.__main__.load_verified", return_value=self.batch)):
            setting.start()
            self.addCleanup(setting.stop)

    def run_build(self, *flags, ok=True):
        result = self.runner.invoke(args=["build", *flags])
        self.assertEqual(result.exit_code, 0 if ok else 1, (result.output, result.exception))
        return result.output

    def test_opt_in_and_repeat_after_stock_change(self):
        from libraryms.models import SimulationEvent, bookBorrowHistory, normalusr
        self.run_build()
        self.assertEqual(normalusr.query.count(), 0)
        self.assertIn("500 名模拟读者", self.run_build("--with-readers"))
        self.assertEqual({b.isbn: b.number for b in self.books.query.all()}, self.batch.state["available"])
        book = self.books.query.first()
        book.number += 3
        self.db.session.commit()
        expected = book.number
        self.assertIn("跳过模拟记录", self.run_build("--with-readers"))
        self.assertEqual(book.number, expected)
        self.assertEqual(normalusr.query.filter_by(password=None).count(), 500)
        self.assertEqual(SimulationEvent.query.count(), len(self.batch.events))
        self.assertEqual(bookBorrowHistory.query.count(), len(self.batch.loans))

    def test_refuse_to_overwrite_stock_or_existing_reader(self):
        from libraryms.models import SimulationBatch, normalusr
        book = self.books.query.first()
        book.number += 1
        self.db.session.commit()
        self.assertIn("库存", self.run_build("--with-readers", ok=False))
        book.number -= 1
        self.db.session.add(normalusr(username="sim_0001"))
        self.db.session.commit()
        self.assertIn("冲突", self.run_build("--with-readers", ok=False))
        self.assertEqual(normalusr.query.count(), 1)
        self.assertEqual(SimulationBatch.query.count(), 0)

    def test_event_failure_rolls_back_readers_loans_and_stock(self):
        from libraryms.models import SimulationBatch, SimulationEvent, normalusr, bookBorrowHistory
        self.db.session.execute(text("""
            CREATE TRIGGER reject_event BEFORE INSERT ON sim_event
            WHEN NEW.event_id=501 BEGIN SELECT RAISE(ABORT, 'test'); END
        """))
        self.db.session.commit()
        self.assertIn("已回滚", self.run_build("--with-readers", ok=False))
        for model in (SimulationBatch, SimulationEvent, normalusr, bookBorrowHistory):
            self.assertEqual(model.query.count(), 0)
        self.assertEqual({b.isbn: b.number for b in self.books.query.all()},
                         {b["isbn"]: b["number"] for b in self.catalog})

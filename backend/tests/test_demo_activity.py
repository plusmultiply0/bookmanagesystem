from collections import Counter
from datetime import date, datetime, timedelta
from unittest import TestCase
from unittest.mock import patch

from flask import Flask
from sqlalchemy import text


class DemoActivityTests(TestCase):
    def setUp(self):
        from libraryms import app, db, models
        from libraryms.loan_ledger import LoanRecord
        from libraryms.recommendation_events import ReaderEvent
        from libraryms.loan_policy import ZONE

        test = Flask(__name__)
        test.config.update(SQLALCHEMY_DATABASE_URI="sqlite://", INDEX_AUTO_SYNC=False)
        db.init_app(test)
        for command in ("build", "seed-activity"):
            test.cli.add_command(app.cli.commands[command])
        ctx = test.app_context()
        ctx.push()
        self.addCleanup(db.engine.dispose)
        self.addCleanup(ctx.pop)
        self.db, self.m, self.loans, self.events = db, models, LoanRecord, ReaderEvent
        db.create_all()
        self.runner = test.test_cli_runner()
        self.today = datetime(2026, 12, 15, 11, tzinfo=ZONE)
        clock = patch("libraryms.demo_activity.clock", return_value=self.today)
        clock.start()
        self.addCleanup(clock.stop)

    def cli(self, *args, success=True):
        result = self.runner.invoke(args=args)
        self.assertEqual(result.exit_code, 0 if success else 1, (result.exception, result.output))
        return result.output

    def snapshot(self):
        return ([b.number for b in self.m.bookitem.query.order_by(self.m.bookitem.bid)],
                [(r.id, r.borrownum, r.returnnum) for r in self.m.bookBorrow.query.order_by(self.m.bookBorrow.id)],
                self.m.bookCollect.query.count(), self.m.bookBorrowHistory.query.count(),
                self.m.bookDefaultRecord.query.count(), self.loans.query.count(), self.events.query.count())

    def test_build_binds_closed_loans_by_role_and_preserves_later_changes(self):
        from libraryms.loan_policy import overdue_days
        from libraryms.loan_migration import candidates
        from libraryms.loan_ledger import owned
        from libraryms.collection_date import CollectionDate

        self.cli("build", "--skip-extra-books")
        self.assertEqual(self.m.bookitem.query.count(), 77)
        self.assertEqual(self.loans.query.count(), 38)
        for username, role, count in (("zjc", "reader", 20), ("zzc", "admin", 18)):
            rows = self.loans.query.filter_by(reader_role=role).order_by(self.loans.borrowed_on).all()
            self.assertEqual(len(rows), count)
            reader = (self.m.normalusr if role == "reader" else self.m.adminusr).query.filter_by(username=username).one()
            expected = count + (2 if role == "reader" else 0)
            self.assertEqual(owned(self.m.bookBorrowHistory, reader).count(), expected)
            self.assertEqual(len({loan.book_id for loan in rows}), count)
            for loan in rows:
                self.assertEqual(loan.reader_name, username)
                self.assertIsNone(loan.active_id)
                self.assertIsNone(loan.issue)
                self.assertLess(loan.borrowed_on, loan.returned_on)
                self.assertEqual(loan.due_on, loan.borrowed_on+timedelta(days=30))
                self.assertLess(loan.returned_on, date(2022, 11, 28) if role == "reader" else self.today.date())
                history = self.db.session.get(self.m.bookBorrowHistory, loan.history_id)
                bill = self.db.session.get(self.m.bookDefaultRecord, loan.bill_id)
                self.assertEqual(history.returndate, loan.returned_on.isoformat())
                self.assertEqual(history.borrowusr, username)
                self.assertEqual(bill.isreturnbook, 1)
                self.assertEqual(overdue_days(loan, bill, self.today), 0)
        self.assertTrue(all(entry.returned_on is None for entry in candidates(True)))
        self.assertEqual(CollectionDate.query.count(), 30)
        collection = self.m.bookCollect.query.join(CollectionDate).first()
        self.db.session.delete(collection)
        self.db.session.commit()
        snapshot = self.snapshot()
        self.cli("build", "--skip-extra-books")
        self.assertEqual(self.cli("seed-activity").count("跳过"), 2)
        self.assertEqual(self.snapshot(), snapshot)

    def legacy(self):
        from libraryms.commands import _add_demo_rows
        _add_demo_rows()
        self.db.session.commit()

    def test_incremental_dry_run_and_recommendation_isolation(self):
        from libraryms import recommendation_model as model
        from libraryms.recommendation_events import event
        from recommendation.events import reader_history

        self.legacy()
        zjc = self.m.normalusr.query.filter_by(username="zjc").one()
        zzc = self.m.adminusr.query.filter_by(username="zzc").one()
        self.assertEqual(zjc.nid, zzc.aid)
        self.db.session.add(event(zjc.nid, "view", "catalog", isbn="9787544258609", event_key="web:before"))
        self.db.session.commit()
        previous = self.snapshot()
        self.assertIn("预计新增", self.cli("seed-activity", "--dry-run"))
        self.assertEqual(self.snapshot(), previous)
        self.cli("seed-activity")
        self.assertEqual(self.snapshot()[:2], previous[:2])
        self.assertEqual(self.events.query.filter_by(event_key="web:before").count(), 1)
        self.assertEqual({row.reader_id for row in self.events.query}, {zjc.nid})
        signals, stats = reader_history(zjc.nid)
        self.assertEqual(stats["input"], stats["output"])
        actions = Counter(s.action for s in signals)
        self.assertEqual(actions["borrow"], 20)
        self.assertEqual(actions["return_approved"], 20)
        self.assertEqual(actions["collect"], 16)
        self.assertGreater(actions["search_click"], 0)
        self.assertGreater(actions["impression"], 0)
        with patch.object(model, "_index", return_value=(None, None)):
            state = model.snapshot()
            engine = model._train(state)
            uid = f"reader:{zjc.nid}"
            self.assertFalse(engine.profiles[uid].cold_start)
            self.assertEqual(len(engine.borrowed[uid]), 20)
            self.assertEqual(sum(engine.index.popularity.values()), 0)
            self.assertEqual(len(model._events(state, [uid])), 1)

    def test_both_accounts_rollback_and_reject_ambiguous_names(self):
        self.legacy()
        previous = self.snapshot()
        self.db.session.execute(text("""
            CREATE TRIGGER reject_admin BEFORE INSERT ON book_borrow_history
            WHEN NEW.borrowusr='zzc' BEGIN SELECT RAISE(ABORT, 'test'); END
        """.replace("book_borrow_history", self.m.bookBorrowHistory.__tablename__)))
        self.db.session.commit()
        self.assertIn("回滚", self.cli("seed-activity", success=False))
        self.assertEqual(self.snapshot(), previous)
        self.db.session.add(self.m.normalusr(username="zzc"))
        self.db.session.commit()
        self.assertIn("重名", self.cli("seed-activity", success=False))
        self.assertEqual(self.snapshot(), previous)

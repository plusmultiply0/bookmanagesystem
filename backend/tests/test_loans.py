"""借阅回归只使用测试应用，绝不连接开发库。"""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from flask import Flask
from flask_jwt_extended import JWTManager


class LoanTests(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import app, db, loan_ledger, models
            from libraryms.account_access import authorize_account
        self.app = Flask(__name__)
        self.app.config.update(SQLALCHEMY_DATABASE_URI="sqlite://", JWT_SECRET_KEY="isolated-test-only")
        db.init_app(self.app)
        JWTManager(self.app)
        self.app.before_request(authorize_account)
        for rule in app.url_map.iter_rules():
            if rule.endpoint != "static":
                self.app.add_url_rule(rule.rule, view_func=app.view_functions[rule.endpoint], methods=rule.methods)
        ctx = self.app.app_context()
        ctx.push()
        db.create_all()
        self.addCleanup(db.engine.dispose)
        self.addCleanup(ctx.pop)
        self.db, self.m, self.ledger = db, models, loan_ledger
        self.client = self.app.test_client()
        self.user = models.normalusr(username="读者甲")
        self.book = models.bookitem(name="同名书", isbn="001", number=3)
        self.now = datetime(2026, 1, 31, 21, tzinfo=timezone(timedelta(hours=8)))
        db.session.add_all([self.user, self.book])
        db.session.commit()

    def issue(self, reader=None, book=None):
        return self.ledger.issue_one(reader or self.user, book or self.book, self.now,
                                     self.now.date() + timedelta(days=30))

    def test_each_copy_has_distinct_ledger_and_projections(self):
        a, b = self.issue(), self.issue()
        self.db.session.commit()
        for field in ("loan_id", "active_id", "history_id", "bill_id"):
            self.assertNotEqual(getattr(a, field), getattr(b, field))
        self.assertEqual(self.m.bookBorrow.query.count(), 2)
        self.assertEqual(self.m.bookBorrowHistory.query.count(), 2)
        self.assertEqual(self.m.bookDefaultRecord.query.count(), 2)

    def test_matching_uses_id_not_title(self):
        other = self.m.bookitem(name=self.book.name, isbn="002", number=4)
        self.db.session.add(other)
        self.db.session.flush()
        with self.assertRaises(self.ledger.LoanError):
            self.ledger.resolve_book({"name": self.book.name})
        with self.assertRaises(self.ledger.LoanError):
            self.ledger.resolve_book({"book_id": other.bid, "isbn": "001"})
        selected = self.ledger.resolve_book({"book_id": other.bid})
        loan = self.issue(book=selected)
        row = self.m.bookBorrowHistory.query.one()
        self.assertEqual(self.ledger.catalog_for([(row, loan), (row, None)]), [other, None])

    def test_owner_key_ignores_changed_display_name_and_separates_roles(self):
        self.issue()
        name = self.user.username
        self.user.username = "已更名"
        replacement = self.m.normalusr(username=name)
        admin = self.m.adminusr(username=name)
        self.db.session.add_all([replacement, admin])
        self.db.session.commit()
        self.assertEqual(admin.aid, self.user.nid)
        for model in self.ledger.LINKS:
            self.assertEqual(self.ledger.owned(model, self.user).count(), 1)
            self.assertEqual(self.ledger.owned(model, replacement).count(), 0)
            self.assertEqual(self.ledger.owned(model, admin).count(), 0)

    def test_migration_dry_run_repeat_and_undo(self):
        from libraryms.loan_migration import migrate
        record = self.ledger.LoanRecord
        record.__table__.drop(self.db.engine)
        old = dict(name=self.book.name, borrowusr=self.user.username, borrowdate="2024-01-01")
        due = "2024-02-01"
        self.db.session.add_all([
            self.m.bookBorrowHistory(**old, returndate=""),
            self.m.bookBorrow(**old, shouldreturndate=due, borrownum=2, returnnum=0, ischecking=0),
            self.m.bookDefaultRecord(**old, shouldreturndate=due, number=2, isreturnbook=0),
            self.m.bookBorrowHistory(name="未知", borrowusr="已注销"),
            self.m.bookBorrowHistory(name="未知", borrowusr="已注销"),
        ])
        self.db.session.commit()
        self.assertIn("仅预演", migrate())
        from sqlalchemy import inspect
        self.assertFalse(inspect(self.db.engine).has_table("loan_records"))
        self.assertIn("待核对 2 条", migrate(apply=True))
        self.assertIn("待新增 0 条", migrate(apply=True))
        entry = record.query.filter_by(issue=None).one()
        self.assertEqual((entry.reader_id, entry.book_id, entry.copies), (self.user.nid, self.book.bid, 2))
        self.assertEqual(entry.due_on.isoformat(), due)
        self.assertEqual(record.query.count(), 3)
        migrate(undo=entry.legacy_batch)
        self.assertFalse(record.query.count())
        self.assertEqual(self.m.bookBorrowHistory.query.count(), 3)
        self.assertEqual(self.book.number, 3)

    def test_migration_marks_ambiguous_and_refuses_undo_after_update(self):
        from click import ClickException
        from libraryms.loan_migration import migrate
        self.db.session.add_all([self.m.bookitem(name=self.book.name), self.m.bookBorrowHistory(
            name=self.book.name, borrowusr=self.user.username, borrowdate="2025-01-01")])
        self.db.session.commit()
        migrate(apply=True)
        entry = self.ledger.LoanRecord.query.one()
        self.assertIsNone(entry.book_id)
        self.assertIn("重名", entry.issue)
        entry.version = 1
        self.db.session.commit()
        with self.assertRaises(ClickException):
            migrate(undo=entry.legacy_batch)

    def test_new_term_uses_calendar_days_legacy_uses_old_clock(self):
        from libraryms.loan_policy import due_date, overdue_days
        self.assertEqual(due_date(self.now).isoformat(), "2026-03-02")
        loan = self.issue()
        later = self.now + timedelta(days=31)
        bill = self.m.bookDefaultRecord.query.one()
        self.assertEqual(overdue_days(loan, bill, later), 1)
        self.assertEqual(overdue_days(None, bill, later), 0)
        loan.pending_on = loan.due_on
        self.assertEqual(overdue_days(loan, bill, later), 0)
        loan.pending_on = None
        self.assertEqual(overdue_days(loan, bill, later), 1)

    def test_pending_counts_towards_limits_and_same_title_can_be_distinct(self):
        from libraryms.loan_policy import check_eligibility
        self.issue()
        second = self.issue()
        pending = self.db.session.get(self.m.bookBorrow, second.active_id)
        pending.borrownum, pending.returnnum, pending.ischecking = 0, 1, 1
        with self.assertRaisesRegex(self.ledger.LoanError, "2 册"):
            check_eligibility(self.user, self.book, self.now)
        other = self.m.bookitem(name=self.book.name, number=5)
        self.db.session.add(other)
        self.db.session.flush()
        check_eligibility(self.user, other, self.now)
        with self.assertRaisesRegex(self.ledger.LoanError, "逾期"):
            check_eligibility(self.user, other, self.now + timedelta(days=32))
        for i in range(3):
            book = self.m.bookitem(name=str(i), number=2)
            self.db.session.add(book)
            self.db.session.flush()
            self.issue(book=book)
        with self.assertRaisesRegex(self.ledger.LoanError, "5 册"):
            check_eligibility(self.user, other, self.now)

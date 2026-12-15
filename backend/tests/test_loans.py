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
        import tempfile
        from pathlib import Path
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        uri = "sqlite:///" + (Path(directory.name) / "loans.db").as_posix()
        self.app.config.update(SQLALCHEMY_DATABASE_URI=uri, JWT_SECRET_KEY="isolated-test-only")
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

    def headers(self, account):
        from libraryms.account_security import AccountSecurity, account_key
        from libraryms.views import issue_token
        role, uid = account_key(account)
        state = AccountSecurity(role=role, account_id=uid, password_hash="test", version="v1")
        self.db.session.add(state)
        self.db.session.commit()
        return {"Authorization": "Bearer " + issue_token(account, state)}

    def clients(self):
        self.admin = self.m.adminusr(username="馆员")
        self.db.session.add(self.admin)
        self.db.session.commit()
        self.staff = self.headers(self.admin)
        self.reader = self.headers(self.user)

    def post(self, path, admin=False, **data):
        return self.client.post(path, json=data, headers=self.staff if admin else self.reader)

    def borrow(self, key="first", **overrides):
        data = dict(borrowusr=self.user.username, name=self.book.name, book_id=self.book.bid,
                    request_id=key, borrownum=1, timestamp=-50, shouldreturndate="2099-01-01")
        return self.post("/toborrow", **{**data, **overrides})

    def pending(self, loan):
        params = dict(id=loan.active_id, loan_id=loan.loan_id, name=loan.title, borrowusr=loan.reader_name,
                      expectedCount=1, expectedPending=0, version=loan.version)
        self.assertEqual(self.post("/beforetoreturn", **params).status_code, 200)
        return dict(params, version=loan.version, returnnum=1)

    def test_checkout_rollback_on_failure_after_writing_history(self):
        from libraryms import loan_service
        from sqlalchemy.exc import SQLAlchemyError
        self.clients()
        def broken(*args):
            self.ledger.issue_one(*args)
            raise SQLAlchemyError("模拟故障")
        with patch.object(loan_service, "issue_one", broken):
            self.assertEqual(self.borrow().status_code, 503)
        self.assertEqual(self.book.number, 3)
        for model in (*self.ledger.LINKS, self.ledger.LoanRecord):
            self.assertEqual(model.query.count(), 0)

    def test_admin_review_is_atomic_and_only_closes_one_copy(self):
        self.clients()
        with patch("libraryms.loan_policy.clock", return_value=self.now):
            first = self.borrow()
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.json["loan"]["shouldreturndate"], "2026-03-02")
            self.assertEqual(self.borrow("second").status_code, 200)
            loan = self.db.session.get(self.ledger.LoanRecord, first.json["loan_id"])
            args = self.pending(loan)
        self.assertEqual(self.book.number, 1)
        self.assertEqual(self.post("/toreturn", **args).status_code, 403)
        self.assertEqual(self.post("/toreturn", True, **dict(args, returnnum=5)).status_code, 409)
        # 让最后一步更新库存失败，之前已刷新的历史、在借和账单也必须回滚。
        self.book.number = None
        self.db.session.commit()
        self.assertEqual(self.post("/toreturn", True, **args).status_code, 409)
        self.assertEqual(self.m.bookBorrow.query.count(), 2)
        self.assertTrue(all(not r.returndate for r in self.m.bookBorrowHistory.query.all()))
        self.assertEqual(self.m.bookDefaultRecord.query.filter_by(isreturnbook=1).count(), 0)
        self.book.number = 1
        self.db.session.commit()
        with patch("libraryms.loan_policy.clock", return_value=self.now + timedelta(days=34)):
            self.assertEqual(self.post("/toreturn", True, **args).status_code, 200)
        self.assertEqual(self.book.number, 2)
        self.assertEqual(self.m.bookBorrow.query.count(), 1)
        self.assertEqual(self.m.bookBorrowHistory.query.filter_by(returndate="").count(), 1)
        self.assertEqual(self.m.bookDefaultRecord.query.filter_by(isreturnbook=1).one().id, loan.bill_id)
        self.assertEqual(self.post("/toreturn", True, **args).status_code, 409)
        self.assertEqual(self.book.number, 2)

    def test_idempotency_and_late_approval_after_rejection(self):
        self.clients()
        first, replay = self.borrow(), self.borrow()
        self.assertEqual(first.json["loan_id"], replay.json["loan_id"])
        self.assertTrue(replay.json["replayed"])
        self.assertEqual(self.book.number, 2)
        other = self.m.bookitem(name="其他", number=1)
        self.db.session.add(other)
        self.db.session.commit()
        self.assertEqual(self.borrow(book_id=other.bid, name=other.name).status_code, 409)
        self.assertEqual(other.number, 1)
        loan = self.ledger.LoanRecord.query.one()
        old = self.pending(loan)
        self.assertEqual(self.post("/denyreturn", True, **old).status_code, 200)
        new = self.pending(loan)
        self.assertNotEqual(old["version"], new["version"])
        self.assertEqual(self.post("/toreturn", True, **old).status_code, 409)
        self.assertEqual(self.post("/toreturn", True, **new).status_code, 200)
        self.assertEqual(self.book.number, 3)

    def simultaneous(self, path, items):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        gate = Barrier(len(items))
        self.db.session.remove()
        def submit(item):
            headers, payload = item
            with self.app.test_client() as client:
                gate.wait(timeout=10)
                return client.post(path, json=payload, headers=headers)
        with ThreadPoolExecutor(max_workers=len(items)) as pool:
            return list(pool.map(submit, items))

    def test_concurrent_checkout_and_approval(self):
        self.clients()
        payload = dict(borrowusr=self.user.username, book_id=self.book.bid, request_id="retry")
        copies = self.simultaneous("/toborrow", [(self.reader, payload)] * 2)
        self.assertEqual([res.status_code for res in copies], [200, 200])
        self.assertEqual(copies[0].json["loan_id"], copies[1].json["loan_id"])
        self.assertEqual(self.m.bookitem.query.one().number, 2)
        args = self.pending(self.ledger.LoanRecord.query.one())
        approvals = self.simultaneous("/toreturn", [(self.staff, args)] * 2)
        self.assertEqual(sorted(r.status_code for r in approvals), [200, 409])
        self.assertEqual(self.m.bookitem.query.one().number, 3)

    def test_concurrent_readers_cannot_borrow_last_copy_twice(self):
        self.clients()
        self.book.number = 1
        other = self.m.normalusr(username="乙")
        self.db.session.add(other)
        self.db.session.flush()
        second = self.headers(other)
        data = dict(book_id=self.book.bid, request_id="same-key")
        responses = self.simultaneous("/toborrow", [
            (self.reader, dict(data, borrowusr=self.user.username)),
            (second, dict(data, borrowusr=other.username)),
        ])
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        self.assertEqual(self.m.bookitem.query.one().number, 0)
        self.assertEqual(self.ledger.LoanRecord.query.count(), 1)

    def test_duplicate_titles_are_distinct_across_reader_ranking_and_admin(self):
        self.clients()
        self.book.type = "科幻"
        other = self.m.bookitem(name=self.book.name, isbn="002", number=2, type="文学")
        self.db.session.add(other)
        self.db.session.commit()
        self.assertEqual(self.borrow().status_code, 200)
        self.assertEqual(self.borrow("more").status_code, 200)
        self.assertEqual(self.borrow("other", book_id=other.bid).status_code, 200)
        ids = set()
        for url in ("/borrowdata?history=false&", "/borrowdata?history=true&", "/defaultdata?"):
            rows = self.client.get(url + "username=读者甲", headers=self.reader).json
            self.assertEqual([r["book"]["isbn"] for r in rows], ["002", "001", "001"])
            keys = {row["loan_id"] for row in rows}
            self.assertEqual(len(keys), 3)
            if ids:
                self.assertEqual(ids, keys)
            ids = keys
        self.assertEqual(self.client.get("/userprofile?username=读者甲", headers=self.reader).json, ["科幻", "文学"])
        ranking = self.client.get("/hotborrowdata").json
        self.assertEqual([(r["isbn"], r["value"]) for r in ranking], [("001", 2), ("002", 1)])
        queue = self.client.get("/usrborrowlistdata", headers=self.staff).json
        self.assertEqual(len(queue), 3)
        self.assertEqual({r["loan_id"] for r in queue}, ids)
        self.assertEqual(self.post("/delbook", True, isbn="001").status_code, 409)
        self.assertEqual(self.post("/todelusr", True, username="读者甲").status_code, 409)
        from libraryms.loan_reports import activity
        self.assertEqual(len(list(activity())), 3)

    def test_migrated_partial_return_preserves_open_history_and_old_fee_rule(self):
        from libraryms.loan_migration import migrate
        self.clients()
        params = dict(borrowusr=self.user.username, name=self.book.name, borrowdate="2026-01-31")
        due = "2026-02-28"
        self.db.session.add_all([self.m.bookBorrowHistory(**params, returndate=""),
            self.m.bookBorrow(**params, borrownum=1, returnnum=1, ischecking=1, shouldreturndate=due),
            self.m.bookDefaultRecord(**params, number=2, shouldreturndate=due, isreturnbook=0,
                                     borrowtimestamp=str(int(self.now.timestamp() * 1000)))])
        self.db.session.commit()
        migrate(apply=True)
        loan = self.ledger.LoanRecord.query.one()
        args = dict(id=loan.active_id, loan_id=loan.loan_id, version=loan.version,
                    borrowusr=loan.reader_name, name=loan.title, returnnum=1)
        self.assertEqual(self.post("/toreturn", True, **args).status_code, 200)
        self.assertEqual(self.m.bookBorrowHistory.query.one().returndate, "")
        self.assertEqual(self.m.bookDefaultRecord.query.one().isreturnbook, 0)
        self.assertEqual(self.book.number, 4)
        self.assertEqual(self.m.bookBorrow.query.one().borrownum, 1)

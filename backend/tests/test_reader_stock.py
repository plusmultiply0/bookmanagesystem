"""通过真实登录校验检查最后一本书的原子扣减和独立流水。"""
from unittest import TestCase

import test_loans


class ReaderStockTests(TestCase):
    def test_borrow_last_copy_and_reject_stale_request(self):
        case = test_loans.LoanTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.clients()
        case.book.number = 2
        case.db.session.commit()
        for remaining in (1, 0):
            response = case.borrow("checkout-" + str(remaining))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["number"], remaining)
        other = case.m.normalusr(username="乙")
        case.db.session.add(other)
        case.db.session.flush()
        case.reader = case.headers(other)
        response = case.borrow("sold-out", borrowusr="乙")
        self.assertEqual((response.status_code, response.json["number"]), (409, 0))
        self.assertEqual(case.borrow("missing", borrowusr="乙", book_id=9999).status_code, 404)
        self.assertEqual(case.book.number, 0)
        for model in case.ledger.LINKS:
            self.assertEqual(model.query.count(), 2)
        self.assertTrue(all(item.borrownum == 1 for item in case.m.bookBorrow.query.all()))
        self.assertTrue(all(item.number == 1 for item in case.m.bookDefaultRecord.query.all()))

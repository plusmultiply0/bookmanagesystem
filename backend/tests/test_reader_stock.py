import os
from unittest import TestCase
from unittest.mock import patch

from flask import Flask


class ReaderStockTests(TestCase):
    def test_borrow_last_copy_and_reject_stale_request(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import db
            from libraryms.models import bookitem, bookBorrow, bookBorrowHistory, bookDefaultRecord
            from libraryms.views import toborrow

        app = Flask(__name__)
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        db.init_app(app)
        app.add_url_rule("/toborrow", view_func=toborrow, methods=["POST"])
        with app.app_context():
            db.create_all()
            db.session.add(bookitem(name="春风", number=2))
            db.session.commit()

        client = app.test_client()
        loan = dict(name="春风", borrowusr="甲", borrownum=1, timestamp=1000,
                    borrowdate="2026-01-31", shouldreturndate="2026-02-28")
        for remaining in (1, 0):
            response = client.post("/toborrow", json=loan)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["number"], remaining)
        response = client.post("/toborrow", json=dict(loan, borrowusr="乙"))
        self.assertEqual((response.status_code, response.json["number"]), (409, 0))
        self.assertEqual(client.post("/toborrow", json=dict(loan, name="已下架")).status_code, 404)
        with app.app_context():
            self.assertEqual(bookitem.query.one().number, 0)
            self.assertEqual(bookBorrow.query.one().borrownum, 2)
            self.assertEqual(bookBorrowHistory.query.one().borrowusr, "甲")
            self.assertEqual(bookDefaultRecord.query.one().number, 2)

from datetime import timedelta
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

from tests import test_management


class OperationsTests(TestCase):
    setUp = test_management.ManagementTests.setUp

    def post(self, path, status=200, **data):
        response = self.client.post("/api/admin/"+path, json=dict(source="live", **data), headers=self.admin)
        self.assertEqual(response.status_code, status, response.data)
        return response.json

    def get(self, path):
        response = self.client.get("/api/admin/"+path, headers=self.admin)
        self.assertEqual(response.status_code, 200, response.data)
        return response.json

    def test_permissions_and_sample(self):
        for path in ("stock", "stock-changes", "import-history", "overdue", "reminders", "books?export=1"):
            url = "/api/admin/"+path
            self.assertEqual(self.client.get(url).status_code, 401)
            self.assertEqual(self.client.get(url, headers=self.user).status_code, 403)
        for path in ("stock-adjust", "stock-policy", "import-preview", "import-confirm", "remind"):
            url = "/api/admin/"+path
            self.assertEqual(self.client.post(url, headers=self.user, json=dict(source="live")).status_code, 403)
            self.assertEqual(self.client.post(url, headers=self.admin, json=dict(source="sample")).status_code, 403)
        self.assertEqual(self.client.get("/api/notifications").status_code, 401)

    @patch("libraryms.index_events.request_sync")
    def test_import_zip_validation_report_and_repeat(self, sync):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.client.application.config.update(CATALOG_PICS=directory.name, INDEX_AUTO_SYNC=True)
        book = dict(name="手机", isbn="9787535486707", author="刘震云", number=3, price="47.60")
        rows = [book, book, dict(book, name="其他"), dict(book, isbn="123"),
                dict(book, isbn="9787213046322", name="球状闪电"),
                dict(book, price=-1), dict(book, number=0.5), dict(book, pubdate="2025-02-29")]
        image = BytesIO()
        Image.new("RGB", (20, 40)).save(image, format="PNG")
        def submit(path, token=None, pic="9787535486707.png"):
            archive = BytesIO()
            with ZipFile(archive, "w") as z:
                z.writestr(pic, image.getvalue())
            archive.seek(0)
            payload = json.dumps(dict(source="live", rows=rows, filename="测试.xlsx", confirmed=[5], token=token))
            return self.client.post("/api/admin/import-"+path, headers=self.admin, data=dict(
                source="live", payload=(BytesIO(payload.encode()), "payload.json"), covers=(archive, "covers.zip")))
        self.assertEqual(submit("preview", pic="../image.png").status_code, 400)
        preview = submit("preview").json
        self.assertEqual([r["status"] for r in preview["items"]],
                         ["new", "duplicate", "conflict", "error", "edition", "error", "error", "error"])
        self.assertEqual(self.models.bookitem.query.count(), 1)
        self.assertFalse(list(Path(directory.name).iterdir()))
        sync.assert_not_called()
        token = preview["token"]
        rows[0]["number"] = 4
        self.assertEqual(submit("confirm", token).status_code, 409)
        rows[0]["number"] = 3
        result = submit("confirm", token)
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.json["batch"]["imported"], 2)
        self.assertEqual(self.models.bookitem.query.count(), 3)
        self.assertTrue((Path(directory.name)/"9787535486707.jpg").is_file())
        self.assertEqual(submit("confirm", token).status_code, 409)
        sync.assert_called_once()
        self.assertEqual(self.get("import-history")["items"][0]["failed"], 5)
        self.assertEqual(len(self.get("import-history?id=1")["items"]), 8)
        self.assertEqual(len(self.get("books?export=1&q=球状闪电")["items"]), 2)
        self.assertEqual(len(self.get("books?export=1&ids=1")["items"]), 1)

    def test_stock_counts_threshold_and_adjustments(self):
        stats = self.get("stock")["stats"]
        self.assertEqual((stats["total"], stats["available"], stats["borrowed"], stats["pending"]), (5, 4, 0, 1))
        self.post("stock-policy", threshold=6, expected=4)
        self.assertEqual(self.get("books?stock=low")["total"], 1)
        params = dict(book_id=1, expected=4, reason="报损")
        self.post("stock-adjust", 400, delta=-5, **params)
        self.post("stock-adjust", delta=-1, **params)
        self.post("stock-adjust", 409, delta=-1, **params)
        self.assertEqual(self.get("stock")["stats"]["total"], 4)
        self.assertEqual(self.client.post("/toeditbook", json=dict(book_id=1, number=8),
                                          headers=self.admin).status_code, 200)
        log = self.get("stock-changes")["items"]
        self.assertEqual([(r["previous"], r["current"]) for r in log], [(3, 8), (4, 3)])

    def test_reminders_follow_identity_and_pending(self):
        from libraryms.loan_ledger import issue_one
        from libraryms.loan_policy import clock
        from libraryms.operations import Reminder
        at = clock()
        reader = self.models.normalusr.query.filter_by(username="读者").one()
        book = self.models.bookitem.query.one()
        items = [issue_one(reader, book, at-timedelta(days=45), at.date()-timedelta(days=d))
                 for d in (1, 8, 31, -3, -4)]
        self.db.session.commit()
        stats = self.get("overdue")["stats"]
        self.assertEqual([stats[k] for k in ("week", "month", "long", "soon")], [1, 1, 1, 1])
        self.assertEqual(self.get("overdue?group=soon")["items"][0]["days"], -3)
        loans = [dict(loan_id=i.loan_id, version=i.version) for i in items]
        self.post("remind", 409, loans=[loans[0], loans[3]])
        self.assertEqual(Reminder.query.count(), 0)
        self.post("remind", loans=loans[:2])
        self.post("remind", 409, loans=loans[:2])
        row = self.db.session.get(self.models.bookBorrow, items[2].active_id)
        row.ischecking, row.returnnum, row.borrownum = 1, 1, 0
        self.db.session.commit()
        self.post("remind", 409, loans=[loans[2]])
        self.assertEqual(Reminder.query.count(), 2)
        url = "/api/notifications"
        self.assertEqual(self.client.get(url, headers=self.admin).json["unread"], 0)
        self.client.post(url+"/read", headers=self.admin, json=dict(source="live", id=1))
        self.assertEqual(self.client.get(url, headers=self.user).json["unread"], 2)
        self.client.post(url+"/read", headers=self.user, json=dict(source="live", id=1))
        self.assertEqual(self.client.get(url, headers=self.user).json["unread"], 1)
        self.client.post(url+"/read", headers=self.user, json=dict(source="live", all=True))
        self.assertTrue(all(r["read"] for r in self.get("reminders")["items"]))

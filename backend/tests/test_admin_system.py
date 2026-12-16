from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from tests import test_management


class SystemTests(TestCase):
    setUp = test_management.ManagementTests.setUp

    def get(self, path, **params):
        response = self.client.get("/api/admin/"+path, headers=self.admin, query_string=params)
        self.assertEqual(response.status_code, 200, response.data)
        return response.json

    def test_permissions_and_confirmation(self):
        for path in ("operation-logs", "index-status", "index-tasks"):
            url = "/api/admin/"+path
            self.assertEqual(self.client.get(url).status_code, 401)
            self.assertEqual(self.client.get(url, headers=self.user).status_code, 403)
            self.assertEqual(self.client.get(url+"?source=sample", headers=self.admin).status_code, 403)
        url = "/api/admin/index-tasks"
        request = dict(source="live", mode="rebuild")
        self.assertEqual(self.client.post(url, json=request, headers=self.user).status_code, 403)
        self.assertEqual(self.client.post(url, headers=self.admin, json=dict(request, source="sample")).status_code, 403)
        self.assertEqual(self.client.post(url, headers=self.admin, json=request).status_code, 400)
        self.assertEqual(self.get("index-tasks")["total"], 0)
        self.assertEqual(self.get("operation-logs", result="failed", group="检索索引")["total"], 1)

    def test_log_filters_masking_diffs_and_failure_rollback(self):
        from libraryms.admin_logs import Log
        info = dict(username="读者", sex="女", tel="13812345678", intro="私密资料", password="绝密")
        self.assertEqual(self.client.post("/toeditusr", json=info, headers=self.admin).status_code, 200)
        saved = Log.query.one()
        self.assertFalse(any(value in saved.changes for value in ("13812345678", "私密资料", "绝密", "读者")))
        saved.created_at = datetime(2026, 10, 20, 16, 0)
        self.db.session.commit()
        old = self.get("operation-logs", start="2026-10-20", end="2026-10-20")
        self.assertEqual(old["total"], 0)
        logs = self.get("operation-logs", start="2026-10-21", end="2026-10-21", operator="馆", group="读者")
        detail = self.get("operation-logs", id=logs["items"][0]["id"])
        self.assertEqual(detail["time"], "2026-10-21T00:00:00")
        self.assertEqual({v["field"] for v in detail["changes"]}, {"性别", "电话", "简介"})
        self.assertEqual(self.get("operation-logs", operator="其他")["total"], 0)
        self.assertEqual(self.client.post("/todelusr", headers=self.admin, json=info).status_code, 409)
        self.assertEqual(self.models.normalusr.query.count(), 2)
        failure = self.get("operation-logs", result="failed")
        self.assertEqual(failure["total"], 1)
        self.assertNotIn("13812345678", str(failure))
        self.assertEqual(self.client.post("/toeditbook", headers=self.admin,
                                          json=dict(book_id=1, number=7)).status_code, 200)
        row = self.get("operation-logs", group="馆藏")["items"][0]
        self.assertEqual(self.get("operation-logs", id=row["id"])["changes"],
                         [dict(field="可借库存", before="4", after="7")])
        self.get("books", export=1)
        self.get("overdue", export=1)
        self.assertEqual(self.get("operation-logs", group="批量导入导出")["total"], 2)

    def indexes(self):
        from services import index_maintenance as indexes
        from embeddings.config import EmbeddingConfig
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        config = EmbeddingConfig(index_path=root/"vector.npz")
        for setting in [patch.object(indexes, "INDEX_PATH", root/"bm25.json"),
                        patch.object(EmbeddingConfig, "from_env", return_value=config),
                        patch("retrieval.bm25_index.document", side_effect=lambda b: b.text.split()),
                        patch("services.semantic_search_service.get_search_service", return_value=None)]:
            self.addCleanup(setting.stop)
            setting.start()
        encoder = patch.object(indexes.EmbeddingEncoder, "encode",
                               side_effect=lambda texts: np.ones((len(texts), 3), dtype=np.float32))
        self.addCleanup(encoder.stop)
        return encoder.start()

    def start(self, mode, expected=200):
        response = self.client.post("/api/admin/index-tasks", headers=self.admin,
                                    json=dict(source="live", mode=mode, confirmation="全量重建"))
        self.assertEqual(response.status_code, expected, response.data)
        return response.json

    def join(self):
        thread = self.client.application.extensions["admin_index_task"]
        thread.join(timeout=8)
        self.assertFalse(thread.is_alive())
        self.db.session.expire_all()

    def test_real_dual_index_files_and_task_history(self):
        encode = self.indexes()
        status = self.get("index-status")
        self.assertEqual(status["missing"], 1)
        self.assertFalse(status["healthy"])
        self.start("check")
        self.join()
        self.assertEqual(self.get("index-tasks")["items"][0]["status"], "failed")
        encode.assert_not_called()
        self.start("sync")
        self.join()
        encode.assert_called_once()
        self.assertTrue(self.get("index-status")["healthy"])
        book = self.models.bookitem.query.one()
        book.author = "新作者"
        self.db.session.commit()
        self.assertEqual(self.get("index-status")["stale"], 1)
        self.start("rebuild")
        self.join()
        self.assertEqual(encode.call_count, 2)
        jobs = self.get("index-tasks")
        self.assertEqual(jobs["state"], "idle")
        self.assertEqual(jobs["total"], 3)
        self.assertTrue(jobs["lastSync"])
        self.assertTrue(jobs["items"][0]["coverage"]["healthy"])
        self.assertEqual(self.get("operation-logs", group="检索索引", result="success")["total"], 2)

    def test_busy_retry_and_safe_failures(self):
        from libraryms.index_monitor import automatic
        self.indexes()
        started, ready = Event(), Event()

        def wait():
            started.set()
            ready.wait(6)
            raise OSError("sensitive/path?password=1234")

        with patch("services.index_maintenance.inspect_indexes", side_effect=wait):
            self.start("check")
            self.assertTrue(started.wait(4))
            try:
                self.assertEqual(self.get("index-tasks")["state"], "running")
                self.start("sync", 409)
            finally:
                ready.set()
                self.join()
        jobs = self.get("index-tasks")
        self.assertNotIn("password", str(jobs))
        self.assertEqual(jobs["items"][0]["status"], "failed")
        with patch("services.index_maintenance.maintain", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                automatic(5)
        tasks = self.get("index-tasks")
        self.assertTrue(tasks["items"][0]["retry_at"])
        self.assertEqual(tasks["items"][0]["mode"], "auto")

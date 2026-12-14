"""验证运行中的服务在前端重新构建后切换入口文件。"""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from jinja2 import FileSystemLoader


class FrontendEntryTests(TestCase):
    def test_new_build_is_visible_without_restarting(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import app

        client = app.test_client()
        with TemporaryDirectory() as folder, patch.object(
            app.jinja_env, "loader", FileSystemLoader(folder)
        ):
            entry = Path(folder) / "index.html"
            entry.write_text('<script src="main.old.js"></script>', encoding="utf-8")
            self.assertIn(b"main.old.js", client.get("/").data)

            # 显式推进时间戳，避免测试受文件系统的时间精度影响。
            updated = entry.stat().st_mtime + 2
            entry.write_text('<script src="main.new.js"></script>', encoding="utf-8")
            os.utime(entry, (updated, updated))
            for path, status in (("/", 200), ("/home/self", 200), ("/missing", 404)):
                with self.subTest(path=path):
                    response = client.get(path)
                    self.assertEqual(response.status_code, status)
                    self.assertTrue(response.cache_control.no_cache)
                    self.assertIn(b"main.new.js", response.data)
                    self.assertNotIn(b"main.old.js", response.data)

import os
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from flask import Flask

from embeddings.books import Book
from embeddings.config import EmbeddingConfig
from services import index_maintenance as indexes


class IndexMaintenanceTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.vector = self.root / "embeddings" / "books.npz"
        self.bm = self.root / "retrieval" / "bm25.json"
        self.config = EmbeddingConfig(index_path=self.vector)
        self.logs = []
        self.books = [Book(1, "原书"), Book(2, "旧书"), Book(3, "  ")]
        self.mock(patch.object(EmbeddingConfig, "from_env", return_value=self.config))
        self.mock(patch.object(indexes, "INDEX_PATH", self.bm))
        self.mock(patch("retrieval.bm25_index.document", side_effect=lambda b: b.text.split()))
        self.encode = self.mock(patch.object(
            indexes.EmbeddingEncoder, "encode",
            side_effect=lambda texts: np.ones((len(texts), 3), dtype=np.float32),
        ))

    def mock(self, setting):
        self.addCleanup(setting.stop)
        return setting.start()

    def sync(self, **kwargs):
        with patch.object(indexes, "load_books", return_value=self.books):
            return indexes.maintain(emit=self.logs.append, **kwargs)

    def contents(self):
        return self.vector.read_bytes(), self.bm.read_bytes()

    def test_preview_incremental_update_and_no_op(self):
        self.assertFalse(self.sync(check=True))
        self.sync(dry_run=True)
        self.encode.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])
        self.sync()
        self.encode.assert_called_once_with([b.text for b in self.books[:2]])
        self.encode.reset_mock()
        old = self.contents()
        self.books[0] = replace(self.books[0], number=0, price="12")
        with patch.object(indexes, "_publish") as publish:
            self.sync()
            publish.assert_not_called()
        self.books = [self.books[0], Book(2, "修订版"), Book(4, "新书")]
        self.assertFalse(self.sync(check=True))
        self.sync(dry_run=True)
        self.assertEqual(old, self.contents())
        self.encode.assert_not_called()
        self.sync()
        self.encode.assert_called_once_with([b.text for b in self.books[1:]])
        self.assertTrue(self.sync(check=True))
        backup, = (self.bm.parent / "backups").iterdir()
        self.assertEqual(old, tuple((backup / p.name).read_bytes() for p in (self.vector, self.bm)))
        self.books.pop()
        self.encode.reset_mock()
        self.sync()
        self.encode.assert_not_called()
        self.assertTrue(self.sync(check=True))

    def test_corrupt_vector_requires_explicit_rebuild(self):
        self.sync()
        self.vector.write_bytes(b"broken")
        self.assertFalse(self.sync(check=True))
        with self.assertRaisesRegex(ValueError, "--rebuild"):
            self.sync()
        self.sync(rebuild=True)
        self.assertTrue(self.sync(check=True))

    def test_incomplete_bm25_or_concurrent_change_cancels_publish(self):
        self.sync()
        old = self.contents()
        self.books.append(Book(4, "增补"))
        with patch("retrieval.bm25_index.document", return_value=[]):
            with self.assertRaisesRegex(ValueError, "校验失败"):
                self.sync()
        with patch.object(indexes, "load_books", side_effect=[self.books, self.books[:-1]]):
            with self.assertRaisesRegex(RuntimeError, "书目发生变化"):
                indexes.maintain(emit=self.logs.append)
        self.assertEqual(old, self.contents())

    def test_failed_second_replace_restores_previous_pair(self):
        self.sync()
        old = self.contents()
        self.books.append(Book(5, "新增"))
        original = Path.replace

        def fail_second(source, target):
            if target == self.bm:
                raise PermissionError("busy")
            return original(source, target)

        with patch.object(Path, "replace", fail_second):
            with self.assertRaises(PermissionError):
                self.sync()
        self.assertEqual(old, self.contents())

    def test_build_opt_in_commit_and_retry(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import app, db
            from libraryms.models import bookitem

        test = Flask(__name__)
        test.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        db.init_app(test)
        test.cli.add_command(app.cli.commands["build"])
        runner = test.test_cli_runner()
        with test.app_context():
            db.create_all()
            result = runner.invoke(args=["build", "--skip-extra-books"])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertFalse(self.vector.exists())
            args = ["build", "--skip-extra-books", "--with-indexes"]
            self.encode.side_effect = RuntimeError("model unavailable")
            result = runner.invoke(args=args)
            self.assertEqual(result.exit_code, 1)
            self.assertIn("数据库已提交", result.output)
            self.assertIn("scripts.rebuild_indexes", result.output)
            self.assertGreater(bookitem.query.count(), 0)
            self.encode.side_effect = lambda texts: np.ones((len(texts), 3), dtype=np.float32)
            result = runner.invoke(args=args)
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertTrue(indexes.maintain(check=True, emit=self.logs.append))
            self.assertEqual(len(indexes.BM25Index.load(self.bm).hashes), bookitem.query.count())

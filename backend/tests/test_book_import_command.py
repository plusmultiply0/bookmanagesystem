import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from flask import Flask
from sqlalchemy import text

from scripts.book_import.export import PICS, write


def row(name="春日", isbn="9780306406157", **changes):
    return dict(dict(name=name, author="陆舟", publish="东风出版社", price="12.00",
                     isbn=isbn, pubdate="2024-02", intro="简介", number=0, type="文学"), **changes)


class BookImportCommandTests(TestCase):
    def setUp(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import app, db, book_seed
            from libraryms.models import bookitem, booknewitem, normalusr, bookBorrowHistory

        test = Flask(__name__)
        test.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        db.init_app(test)
        for command in ("build", "import-books"):
            test.cli.add_command(app.cli.commands[command])
        context = test.app_context()
        context.push()
        self.addCleanup(context.pop)
        db.create_all()
        self.runner = test.test_cli_runner()
        self.db, self.books, self.pending = db, bookitem, booknewitem
        self.users, self.history = normalusr, bookBorrowHistory

        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "books.json"
        self.pics = Path(temp.name) / "pics"
        self.pics.mkdir()
        settings = patch.multiple(book_seed, BOOKS_FILE=self.path, PICS=self.pics)
        settings.start()
        self.addCleanup(settings.stop)

    def prepare(self, *books):
        write(self.path, books)
        cover = (PICS / "9787020128495.jpg").read_bytes()
        for book in books:
            (self.pics / (book["isbn"] + ".jpg")).write_bytes(cover)

    def command(self, *args, success=True):
        result = self.runner.invoke(args=args)
        self.assertEqual(result.exit_code, 0 if success else 1, (result.output, result.exception))
        return result.output

    def test_import_is_scoped_and_repeatable(self):
        self.db.session.add(self.books(name="旧书", isbn="0-306-40615-2", number=9))
        self.db.session.add(self.pending(name="待审", isbn="9780804429573"))
        self.db.session.commit()
        self.prepare(row(), row("另名", "9780804429573"), row("待 审", "9787521708035"),
                     row("夏天", "9787572611971"), row("夏天", "9787111726340"),
                     row("夏天另版", "9787572611971"))
        self.assertIn("预计新增 1 条", self.command("import-books", "--dry-run"))
        self.assertEqual(self.books.query.count(), 1)
        self.assertIn("新增 1 条", self.command("import-books"))
        self.assertIn("新增 0 条", self.command("import-books"))
        self.assertEqual(self.books.query.count(), 2)
        self.assertEqual(self.books.query.filter_by(name="旧书").one().number, 9)
        self.assertEqual(self.books.query.filter_by(name="夏天").one().number, 0)
        self.assertEqual(self.pending.query.count(), 1)
        self.assertEqual((self.users.query.count(), self.history.query.count()), (0, 0))

    def test_build_on_empty_database_then_repeat(self):
        self.prepare(row(), row("白夜行", "9780804429573"))
        self.assertIn("新增 1 条", self.command("build"))
        counts = self.books.query.count(), self.users.query.count(), self.history.query.count()
        self.assertTrue(all(counts))
        self.assertEqual(self.books.query.filter_by(name="春日").count(), 1)
        self.assertEqual(self.books.query.filter_by(name="白夜行").count(), 1)
        self.command("build")
        self.assertEqual(counts, (self.books.query.count(), self.users.query.count(), self.history.query.count()))

    def test_build_without_private_files(self):
        self.command("import-books", success=False)
        self.command("build")
        self.assertTrue(self.books.query.count())

    def test_auto_sync_only_after_real_import(self):
        self.runner.app.config["INDEX_AUTO_SYNC"] = True
        self.prepare(row())
        with patch("libraryms.commands._sync_indexes") as sync:
            self.command("import-books", "--dry-run")
            sync.assert_not_called()
            self.command("import-books")
            self.command("import-books")
            sync.assert_called_once_with(automatic=True)
            self.command("build", "--with-indexes")
            self.assertEqual(sync.call_count, 2)
            sync.assert_called_with(automatic=False)

    def test_invalid_file_or_missing_cover_writes_nothing(self):
        for change in (dict(bid=42), dict(number=-1), dict(number=True), dict(price="NaN"),
                       dict(isbn="9780306406151"), dict(pubdate="2026-02-29"), dict(intro="长" * 3001)):
            with self.subTest(change=list(change)):
                write(self.path, [row(**change)])
                self.assertIn("第 1 条", self.command("import-books", success=False))
        self.prepare(row())
        write(self.path, [row(), row("夏天", "9780804429573")])
        self.assertIn("缺少封面", self.command("build", success=False))
        self.assertEqual((self.books.query.count(), self.users.query.count()), (0, 0))

    def test_insert_failure_rolls_back_entire_batch(self):
        self.prepare(row(), row("夏天", "9780804429573"))
        self.db.session.execute(text("""
            CREATE TRIGGER reject_second BEFORE INSERT ON bookitem
            WHEN NEW.isbn = '9780804429573'
            BEGIN SELECT RAISE(ABORT, 'test'); END
        """))
        self.db.session.commit()
        for command in ("import-books", "build"):
            self.assertIn("已回滚", self.command(command, success=False))
            self.assertEqual(self.books.query.count(), 0)
            self.assertEqual(self.history.query.count(), 0)
            self.assertEqual(self.users.query.count(), 0)

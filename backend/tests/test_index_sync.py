import os
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from flask import Flask

from services import index_sync


class IndexEventTests(TestCase):
    def setUp(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import db, models
        self.db, self.models = db, models
        self.app = Flask(__name__)
        self.app.config.update(SQLALCHEMY_DATABASE_URI="sqlite://", INDEX_AUTO_SYNC=True)
        db.init_app(self.app)
        ctx = self.app.test_request_context()
        ctx.push()
        self.addCleanup(ctx.pop)
        db.create_all()
        signal = patch("libraryms.index_events.request_sync")
        self.signal = signal.start()
        self.addCleanup(signal.stop)

    def test_only_committed_searchable_changes_notify(self):
        session = self.db.session
        pending = self.models.booknewitem(name="待审")
        session.add(pending)
        session.commit()
        session.delete(pending)
        session.commit()
        self.signal.assert_not_called()
        book = self.models.bookitem(name="书名", price="37", number=2)
        session.add(book)
        session.flush()
        self.signal.assert_not_called()
        book.author = "作者"
        session.commit()
        self.signal.assert_called_once_with(self.app)
        self.signal.reset_mock()
        book.number, book.price, book.pubdate = 1, "38", "2025"
        session.commit()
        self.models.bookitem.query.update({"number": 2})
        session.commit()
        self.signal.assert_not_called()
        for field in ("name", "author", "publish", "type", "intro"):
            with self.subTest(field=field):
                setattr(book, field, "更新" + field)
                session.commit()
                self.signal.assert_called_once_with(self.app)
                self.signal.reset_mock()
        session.delete(book)
        session.commit()
        self.signal.assert_called_once_with(self.app)

    def test_rollback_and_nested_transactions(self):
        session = self.db.session
        session.add(self.models.bookitem(name="回滚"))
        session.flush()
        session.rollback()
        nested = session.begin_nested()
        session.add(self.models.bookitem(name="保存点回滚"))
        session.flush()
        nested.rollback()
        session.commit()
        self.signal.assert_not_called()
        with session.begin_nested():
            session.add(self.models.bookitem(name="保存点提交"))
        self.signal.assert_not_called()
        session.commit()
        self.signal.assert_called_once_with(self.app)

    def test_disabled(self):
        self.app.config["INDEX_AUTO_SYNC"] = False
        self.db.session.add(self.models.bookitem(name="跳过"))
        self.db.session.commit()
        self.signal.assert_not_called()
        index_sync.request_sync(self.app)
        self.assertNotIn("index_sync", self.app.extensions)


class IndexWorkerTests(TestCase):
    def test_coalesce_retry_and_changes_during_build(self):
        app = Flask(__name__)
        app.config["INDEX_AUTO_SYNC"] = True
        worker = index_sync.IndexSync(app, delay=0.01, retry=0.01)
        started, release, completed = Event(), Event(), Event()

        def refresh():
            if sync.call_count == 1:
                started.set()
                release.wait(3)
            elif sync.call_count == 2:
                raise OSError("temporarily unavailable")
            else:
                completed.set()

        with patch.object(index_sync, "synchronize", side_effect=refresh) as sync, \
                patch.object(index_sync, "IndexSync", return_value=worker) as factory, \
                self.assertLogs("services.index_sync", level="WARNING"):
            try:
                index_sync.request_sync(app)
                self.assertTrue(started.wait(3))
                for _ in range(12):
                    index_sync.request_sync(app)
                release.set()
                self.assertTrue(completed.wait(3))
            finally:
                release.set()
                index_sync.stop_sync(app)
        factory.assert_called_once_with(app)
        self.assertEqual(sync.call_count, 3)
        self.assertFalse(worker.thread.is_alive())

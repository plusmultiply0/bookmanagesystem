import os
from unittest import TestCase
from unittest.mock import patch

from flask import Flask

from services.catalog_qa import lookup_catalog


class CatalogQATests(TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            from libraryms import db
            from libraryms.models import bookitem, booknewitem
            from services import book_service

        app = Flask(__name__)
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        db.init_app(app)
        with app.app_context():
            db.create_all()
            db.session.add_all([
                bookitem(bid=1, name="三体", author="刘慈欣", number=0,
                         isbn="9787536692930", intro="人类与外星文明的故事。"),
                bookitem(bid=2, name="三体Ⅱ", number=3, isbn="978-7-5366-9296-1"),
                bookitem(bid=3, name="同名书", number=None),
                bookitem(bid=4, name="同名书", number=1),
                booknewitem(bid=5, name="待审书", number=9),
            ])
            db.session.commit()
        catalog = patch.object(book_service, "flask_app", app)
        catalog.start()
        cls.addClassCleanup(catalog.stop)

    def test_stock_and_metadata_for_exact_title(self):
        for question in ("三体", "《三体》的作者是谁？", "请问三体还有库存吗？", "三体是谁写的"):
            with self.subTest(question=question):
                result = lookup_catalog(question, 5)
                self.assertEqual([book.key for book in result.sources], [1])
                self.assertIn("刘慈欣", result.answer)
                self.assertIn("库存 0 本", result.answer)
                self.assertFalse(result.fallback)
        self.assertIn("人类与外星文明", lookup_catalog("介绍一下《三体》", 3).answer)

    def test_isbn_ignores_separators_on_both_sides(self):
        self.assertEqual(lookup_catalog("ISBN 978-7-5366-9293-0", 3).sources[0].key, 1)
        self.assertEqual(lookup_catalog("9787536692961", 3).sources[0].key, 2)

    def test_unknown_stock_and_duplicate_titles(self):
        result = lookup_catalog("《同名书》还有几本？", 1)
        self.assertEqual([book.key for book in result.sources], [3])
        self.assertIn("库存未知", result.answer)

    def test_explicit_misses_and_open_queries(self):
        for question in ("《待审书》", "三体Ⅲ库存", "9787536692999"):
            self.assertEqual(lookup_catalog(question, 3).sources, [])
        for question in ("类似《三体》的书", "推荐几本科幻小说", "有没有关于明朝历史的书"):
            self.assertIsNone(lookup_catalog(question, 3))

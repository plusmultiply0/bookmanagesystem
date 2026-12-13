import os
import unittest
from unittest.mock import patch

from flask import Flask

from embeddings.books import Book, load_books


class BookTest(unittest.TestCase):
    def test_text_normalizes_whitespace_and_prioritizes_metadata(self):
        book = Book(
            bid=5,
            name="  白夜行 ",
            author="[日]\t 东野圭吾",
            type="推理",
            publish="南海出版公司",
            intro="第一行\r\n  第二行",
        )
        self.assertEqual(
            book.text,
            "书名：白夜行\n作者：[日] 东野圭吾\n分类：推理\n出版社：南海出版公司\n简介：第一行 第二行",
        )

    def test_text_omits_empty_fields(self):
        self.assertEqual(Book(1, name=" ", intro="  ").text, "")
        self.assertEqual(Book(2, publish="", intro="内容").text, "简介：内容")

    def test_load_books_reads_only_approved_books_in_id_order(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            import libraryms
            from libraryms import db
            from libraryms.models import bookitem, booknewitem

        # 使用独立的内存库，即使其他测试先导入了 libraryms 也不会触碰项目数据库。
        app = Flask(__name__)
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        db.init_app(app)
        with app.app_context():
            db.create_all()
            db.session.add_all([
                bookitem(bid=9, name="白夜行", number=0, price="39", type="推理"),
                bookitem(bid=2, name="白夜行", author="东野圭吾", intro="简介"),
                booknewitem(bid=3, name="待审核"),
            ])
            db.session.commit()

        with patch.object(libraryms, "app", app):
            books = load_books()
        self.assertEqual(books, [
            Book(bid=2, name="白夜行", author="东野圭吾", intro="简介"),
            Book(bid=9, name="白夜行", type="推理", price="39", number=0),
        ])

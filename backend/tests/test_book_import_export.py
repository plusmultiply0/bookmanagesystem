import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.book_import.export import export, read, simulated_stock, write


class BookExportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.pics = self.data / "pics"
        self.rows = []
        (self.data / "metadata").mkdir()
        (self.data / "artwork").mkdir()
        write(self.data / "catalog.json", {"bookitem": [], "booknewitem": []})
        self.cover = (Path(__file__).resolve().parents[1] / "pics" / "9787020128495.jpg").read_bytes()

    def add(self, title, isbn, **extra):
        n = len(self.rows) + 1
        self.rows.append(dict(no=n, title=title, author="陆舟", sourceTitle=title,
                              sourceAuthor="陆舟", category="文学", state="新增候选"))
        write(self.data / "preview.json", {"rows": self.rows})
        detail = dict(title=title, author="陆舟", publisher="东风出版社", isbn=isbn,
                      price=12, intro="简介", publishTime="2024-02-29 00:00:00")
        detail.update(extra)
        write(self.data / "metadata" / f"{n}.json", detail)
        path = self.data / "artwork" / f"{n}.img"
        path.write_bytes(self.cover)
        return path

    def run_export(self):
        return export(self.data, self.pics, install=True)

    def test_dry_run_then_repeat_install(self):
        self.add("春日", "0-306-40615-2", username="anonymous", progress=8, publishTime="2024-02")
        self.assertEqual(export(self.data, self.pics)["ready"], 1)
        self.assertFalse(self.pics.exists())
        self.assertFalse((self.data / "books.json").exists())
        self.assertEqual(self.run_export()["new_images"], 1)
        self.assertEqual(self.run_export()["new_images"], 0)
        self.assertEqual(read(self.data / "books.json"), [
            dict(name="春日", author="陆舟", publish="东风出版社", price="12.00",
                 isbn="9780306406157", pubdate="2024-02", intro="简介", number=0, type="文学")
        ])
        self.assertEqual((self.pics / "9780306406157.jpg").read_bytes(), self.cover)
        self.assertNotIn("anonymous", json.dumps(read(self.data / "books_manifest.json")))

    def test_no_overwrite_and_no_unusable_jpeg(self):
        self.add("春日", "9780306406157")
        self.add("冬日", "9780804429573").write_bytes(b"bad image")
        self.pics.mkdir()
        old = self.pics / "9780306406157.jpg"
        old.write_bytes(b"original")
        self.assertEqual(self.run_export()["ready"], 0)
        self.assertEqual(old.read_bytes(), b"original")
        self.assertEqual(list(self.pics.iterdir()), [old])

    def test_stock_bands_and_reproducible_export(self):
        for count, low, high in [(None, 2, 4), (499, 2, 4), (500, 5, 8), (4999, 5, 8),
                                 (5000, 9, 14), (19999, 9, 14), (20000, 15, 24)]:
            self.assertIn(simulated_stock("9780306406157", count), range(low, high + 1))
        self.add("春日", "9780306406157", newRatingCount=22000)
        default = self.run_export()
        self.assertEqual(default["initial_copies"], 0)
        preview = export(self.data, self.pics, simulate_stock=True)
        self.assertEqual(read(self.data / "books.json")[0]["number"], 0)
        export(self.data, self.pics, simulate_stock=True, install=True)
        self.assertEqual(self.run_export()["initial_copies"], preview["initial_copies"])
        self.assertEqual(read(self.data / "books.json")[0]["number"], preview["initial_copies"])
        self.assertIn(preview["initial_copies"], range(15, 25))

    def test_duplicates_and_bad_fields_stay_out(self):
        self.add("春日", "9780306406157")
        self.add("春日·下", "0-306-40615-2")
        self.add("春 日", "9780804429573")
        self.add("冬日", "")
        self.add("初夏", "9780804429573", publishTime="2024-13")
        self.add("盛夏", "9780804429573", price="unknown")
        self.assertEqual(self.run_export()["ready"], 1)
        self.assertEqual(len(read(self.data / "books_pending.json")), 5)

    def test_supplement_cannot_reuse_catalog_isbn(self):
        self.add("春日", "")
        write(self.data / "catalog.json", {"bookitem": [], "booknewitem": [
            {"name": "春日（另版）", "isbn": "9780306406157"}]})
        write(self.data / "editions.json", {"1": dict(original="春日", isbn="0-306-40615-2", source="本地核对")})
        self.assertEqual(self.run_export()["ready"], 0)
        self.assertEqual(list(self.pics.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

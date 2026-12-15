import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from scripts.book_import.preview import classify, isbn13, match_editions, save


def source(i, title, author="陆舟", **kw):
    return dict(id=str(i), title=title, author=author, **kw)


EMPTY = {"bookitem": [], "booknewitem": []}


class BookPreviewTests(unittest.TestCase):
    def test_isbn_normalization_and_checksum(self):
        self.assertEqual(isbn13("0-306-40615-2"), "9780306406157")
        self.assertEqual(isbn13("0-8044-2957-X"), "9780804429573")
        self.assertEqual(isbn13("9780306406151"), "")
        self.assertEqual(isbn13("not an ISBN"), "")

    def test_existing_and_pending_are_both_excluded(self):
        catalog = {"bookitem": [dict(bid=5, name="冬·月", author="[日]山田", isbn="0-306-40615-2")],
                   "booknewitem": [dict(bid=9, name="季风", author="陆舟", isbn=None)]}
        rows = classify([source(1, "冬 月", "山田"), source(2, "季风"),
                         source(3, "备用题名", isbn="9780306406157"), source(4, "冬月")], catalog, {})
        self.assertEqual([r["state"] for r in rows], ["已有馆藏", "已有待审", "已有馆藏", "需要复核"])

    def test_volume_and_subtitle_preserved_and_title_collision_held(self):
        books = [source(1, "远航（上）"), source(2, "远航（下）"), source(3, "远航(上)"),
                 source(4, "远航（上）", "高天"), source(5, "远航：回家"), source(6, "远航：启程")]
        self.assertEqual([r["state"] for r in classify(books, EMPTY, {})],
                         ["新增候选", "新增候选", "批内重复", "需要复核", "新增候选", "新增候选"])

    def test_private_metadata_never_reaches_output(self):
        books = [source(1, "=危险</script>", readingTime=88, progress=54, username="private-user")]
        rows = classify(books, EMPTY, {})
        with TemporaryDirectory() as d:
            save(Path(d), {}, rows)
            for file in Path(d).iterdir():
                text = file.read_text(encoding="utf-8-sig")
                for value in ("private-user", "readingTime", "progress"):
                    self.assertNotIn(value, text)
            self.assertNotIn("危险</script>", (Path(d) / "preview.html").read_text(encoding="utf8"))
            with (Path(d) / "preview.csv").open(encoding="utf-8-sig") as f:
                self.assertTrue(list(csv.reader(f))[1][2].startswith("'="))

    def test_no_set_isbn_or_shared_edition_is_assigned_to_individual_books(self):
        rows = classify([source(1, "甲"), source(2, "乙")], EMPTY, {})
        with TemporaryDirectory() as d:
            p = Path(d) / "catalog.zip"
            lines = ["1,CNMARC,1,陆舟著,,,2010,9780306406157,出版社,甲,CNY10",
                     "2,CNMARC,1,陆舟著,,,2010,9780306406157,出版社,乙,CNY10",
                     "3,CNMARC,1,陆舟著,,,2010,9780804429573,出版社,甲,CNY80(全8册)"]
            with ZipFile(p, "w") as z:
                z.writestr("books.csv", "\n".join(lines).encode("gb18030"))
            match_editions(rows, p, EMPTY)
        self.assertEqual([r["editions"] for r in rows], [[], []])

    def test_invalid_and_incomplete_entries_are_not_candidates(self):
        rows = classify([source(1, "甲", ""), source(2, "乙", isbn="9780000000001"),
                         source(3, "丙"*51), source(4, "节选", "公众号")], EMPTY, {})
        self.assertFalse(any(r["state"] == "新增候选" for r in rows))
        with self.assertRaises(ValueError):
            classify([source(1, "甲"), source(1, "乙")], EMPTY, {})


if __name__ == "__main__":
    unittest.main()

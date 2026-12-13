from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from embeddings.index import BookIndex, BuildStats, build_index


class BookIndexTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "index" / "books.npz"
        self.texts = {8: "月亮", 4: "太阳", 5: "金星"}
        self.index, self.stats = build_index(
            self.texts, "test", lambda texts: [[3, 4], [0, 2], [0, 2]]
        )

    def test_round_trip_normalizes_and_sorts_ties_by_bid(self):
        self.assertEqual(self.stats, BuildStats(3, 0, 0))
        self.index.save(self.path)
        loaded = BookIndex.load(self.path, "test")
        self.assertEqual(loaded.vectors.dtype, np.float32)
        np.testing.assert_allclose(loaded.vectors[0], [0.6, 0.8])
        self.assertEqual(loaded.search([0, 7], 2), [(5, 1.0), (8, 1.0)])
        results = loaded.search([0, -2], 10)
        self.assertEqual([bid for bid, _ in results], [4, 5, 8])
        self.assertAlmostEqual(results[0][1], -0.8)

    def test_incremental_update_tracks_ids_across_row_changes(self):
        self.index.save(self.path)
        previous = BookIndex.load(self.path, "test")
        encode = Mock(return_value=[[1, 0], [-1, 0]])
        updated, stats = build_index(
            {8: "月亮", 9: "地球", 5: "火星"}, "test", encode, previous
        )
        encode.assert_called_once_with(["火星", "地球"])
        self.assertEqual(stats, BuildStats(2, 1, 1))
        self.assertEqual(updated.ids.tolist(), [5, 8, 9])
        np.testing.assert_array_equal(updated.vectors, [[1, 0], [0, 1], [-1, 0]])

    def test_unchanged_and_empty_catalogs_skip_model(self):
        encode = Mock()
        unchanged, stats = build_index(self.texts, "test", encode, self.index)
        self.assertEqual(stats, BuildStats(0, 3, 0))
        np.testing.assert_array_equal(unchanged.vectors, self.index.vectors)
        empty, stats = build_index({}, "test", encode, unchanged)
        self.assertEqual(stats, BuildStats(0, 0, 3))
        self.assertEqual(empty.search([1, 0], 3), [])
        initial, _ = build_index({}, "test", encode)
        initial.save(self.path)
        self.assertEqual(BookIndex.load(self.path, "test").vectors.shape, (0, 0))
        encode.assert_not_called()

    def test_rejects_invalid_queries_and_embeddings(self):
        for vector in ([1], [0, 0], [1, np.inf], [np.nan, 0], [[1, 0]]):
            with self.subTest(vector=vector), self.assertRaises(ValueError):
                self.index.search(vector, 1)
        with self.assertRaises(ValueError):
            self.index.search([1, 0], 0)
        for vectors in ([[1]], [[0, 0]], [[np.nan, 1]], [1, 2], [[1, 2], [3, 4]]):
            with self.subTest(vectors=vectors), self.assertRaises(ValueError):
                build_index({1: "地球"}, "test", lambda texts: vectors, self.index)

    def test_rejects_incompatible_or_corrupt_files(self):
        self.index.save(self.path)
        with self.assertRaises(ValueError):
            BookIndex.load(self.path, "other")
        with self.assertRaises(ValueError):
            build_index(self.texts, "other", Mock(), self.index)
        with np.load(self.path, allow_pickle=False) as data:
            valid = dict(data)
        for invalid in (
            {"version": -1},
            {"ids": [4, 4, 8]},
            {"hashes": np.array([{}, {}, {}], dtype=object)},
            {"vectors": np.zeros((3, 2), dtype=np.float32)},
            {"vectors": self.index.vectors[:2]},
        ):
            np.savez(self.path, **(valid | invalid))
            with self.assertRaises(ValueError):
                BookIndex.load(self.path, "test")
        self.path.write_bytes(b"broken")
        with self.assertRaises(ValueError):
            BookIndex.load(self.path, "test")

    def test_failed_write_preserves_original_and_cleans_up(self):
        self.index.save(self.path)
        original = self.path.read_bytes()
        with patch("numpy.savez_compressed", side_effect=OSError("full")):
            with self.assertRaises(OSError):
                self.index.save(self.path)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

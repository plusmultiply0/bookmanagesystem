"""使用独立 SQLite 书库，验证 API、模型缓存和增量建库之间的配合。"""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
from flask import Flask

from embeddings.config import EmbeddingConfig
from scripts.build_embeddings import build
from services.semantic_search_service import SemanticSearchService


class SemanticIntegrationTests(TestCase):
    def test_catalog_updates_and_recovery_without_server_restart(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite://"):
            import libraryms
            from libraryms import db
            from libraryms.models import bookitem, booknewitem
            from main import app

        catalog = Flask(__name__)
        catalog.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        db.init_app(catalog)
        with catalog.app_context():
            db.create_all()
            db.session.add_all([
                bookitem(bid=1, name="三体", number=5),
                bookitem(bid=2, name="球状闪电", number=2),
                booknewitem(bid=3, name="待审核"),
            ])
            db.session.commit()

        def encode(texts):
            return np.array([[1, 0] if "三体" in text else [1, 1] for text in texts])

        def search():
            response = client.get("/api/books/semantic-search", params={"q": "科幻"})
            self.assertEqual(response.status_code, 200)
            return response.json()

        with TemporaryDirectory() as folder, TestClient(app) as client, patch.object(
            libraryms, "app", catalog
        ), patch("services.book_service.flask_app", catalog), patch(
            "embeddings.encoder.EmbeddingEncoder.encode", side_effect=encode
        ), patch("embeddings.encoder.EmbeddingEncoder.encode_query", return_value=[1, 0]):
            config = EmbeddingConfig(index_path=Path(folder) / "books.npz")
            service = SemanticSearchService(config)
            with patch("services.semantic_search_service._service", service), patch("builtins.print"):
                build(config)
                self.assertEqual([row["key"] for row in search()], [1, 2])
                with catalog.app_context():
                    db.session.get(bookitem, 1).number = 0
                    db.session.get(bookitem, 2).name = "球状闪电（新版）"
                    db.session.commit()
                with self.assertLogs("services.semantic_search_service", level="WARNING"):
                    results = search()
                self.assertEqual([(row["key"], row["number"]) for row in results], [(1, 0)])
                build(config)
                self.assertEqual(search()[1]["name"], "球状闪电（新版）")

                config.index_path.write_bytes(b"broken")
                with patch("api.books.logger.exception"):
                    failed = client.get("/api/books/semantic-search", params={"q": "科幻"})
                self.assertEqual(failed.status_code, 503)
                keyword = client.get("/api/books/search", params={"q": "三体"})
                self.assertEqual(keyword.status_code, 200)
                self.assertNotIn("score", keyword.json()[0])
                build(config, rebuild=True)
                self.assertEqual(len(search()), 2)

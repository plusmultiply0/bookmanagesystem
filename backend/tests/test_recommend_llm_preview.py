import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from recommendation.dataset import START, Book, Dataset
from recommendation.events import clean
from scripts.evaluate_recall import main, preview
from test_recommend_dataset import row
from test_recommend_selection import choice


class PreviewTests(unittest.TestCase):
    def setUp(self):
        books = {str(i): Book("编程", START, 2, name="算法入门" + str(i)) for i in range(13)}
        readers = {"sim_0001": START}
        rows = [row(1, "borrow", isbn="0", user_id="sim_0001")]
        events, stats = clean(rows, {code: START for code in books}, readers)
        self.data = Dataset("demo", books, readers, events, stats)

    @patch("services.llm_service.LLMService.generate")
    def test_preview_opt_in_and_verified_metadata(self, generate):
        initial = preview(self.data, {}, "sim_0001")
        self.assertEqual(initial["rerank_status"], "local")
        self.assertEqual(initial["comparison"], dict(model_reasons=0, local_reasons=10,
                                                     entered_top_k=0, changed_positions=0))
        generate.assert_not_called()
        generate.return_value = {"items": [choice(12, basis="category")]}
        output = io.StringIO()
        with (patch.dict(os.environ, LLM_API_KEY="fixture", RAG_ENABLED="true",
                         RECOMMEND_LLM_ENABLED="true", RECOMMEND_LLM_CANDIDATES="20"),
              patch("scripts.evaluate_recall.load_stage2", return_value=self.data),
              patch("scripts.evaluate_recall.EmbeddingConfig.from_env") as config,
              patch("sys.argv", ["evaluate_recall", "--preview", "sim_0001", "--llm"]),
              redirect_stdout(output)):
            config.return_value.index_path.is_file.return_value = False
            main()
        generate.assert_called_once()
        data = json.loads(output.getvalue())
        self.assertEqual(data["rerank_status"], "partial")
        self.assertEqual(data["comparison"], dict(model_reasons=1, local_reasons=9,
                                                  entered_top_k=1, changed_positions=10))
        picks = data["items"]
        self.assertEqual(len(picks), 10)
        self.assertEqual(picks[0]["original_rank"], 12)
        self.assertEqual(picks[0]["reason_source"], "llm")
        self.assertEqual(picks[0]["basis"], "category")
        self.assertEqual(picks[1:], initial["items"][:9])
        self.assertNotIn("fixture", output.getvalue())

    @patch("scripts.evaluate_recall.load_stage2")
    def test_no_batch_inference(self, load):
        with patch("sys.argv", ["evaluate_recall", "--llm"]), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as exc:
                main()
        self.assertEqual(exc.exception.code, 2)
        load.assert_not_called()

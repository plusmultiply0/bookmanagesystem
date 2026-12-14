"""对融合候选进行离线交叉编码。推理失败时由调用方保留原排序。"""

import logging
import math
from dataclasses import replace
from threading import Lock

from embeddings.config import BACKEND_DIR
from embeddings.encoder import select_device
from retrieval.config import RERANKER_REVISION


MODEL_DIR = BACKEND_DIR / "data/models/models--BAAI--bge-reranker-base/snapshots" / RERANKER_REVISION
logger = logging.getLogger(__name__)


class Reranker:
    def __init__(self, config):
        self.config = config
        self.device = self._model = self._tokenizer = None
        self.lock = Lock()

    def _load(self):
        if not (MODEL_DIR / "model.safetensors").is_file():
            raise FileNotFoundError("请先运行 python -m scripts.download_reranker")
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        options = dict(local_files_only=True, trust_remote_code=False)
        self._tokenizer = AutoTokenizer.from_pretrained(MODEL_DIR, **options)
        model = AutoModelForSequenceClassification.from_pretrained(
            MODEL_DIR, use_safetensors=True, **options
        )
        self._model = model.to(self.device).eval()

    def _predict(self, query, documents):
        if self._model is None:
            self._load()
        import torch

        scores = []
        batch = self.config.reranker_batch_size
        with torch.inference_mode():
            for start in range(0, len(documents), batch):
                texts = documents[start:start + batch]
                inputs = self._tokenizer(
                    [query] * len(texts), texts, padding=True, truncation=True,
                    max_length=self.config.reranker_max_length, return_tensors="pt",
                ).to(self.device)
                scores.extend(self._model(**inputs).logits.flatten().cpu().tolist())
        if len(scores) != len(documents) or not all(map(math.isfinite, scores)):
            raise ValueError("重排模型输出无效")
        return scores

    def _scores(self, query, documents):
        if self.device is None:
            self.device = select_device(self.config.reranker_device)
        try:
            return self._predict(query, documents)
        except (RuntimeError, AssertionError):
            if self.device != "cuda" or self.config.reranker_device != "auto":
                raise
            logger.warning("重排 GPU 推理失败，切换至 CPU")
            self.device, self._model = "cpu", None
        return self._predict(query, documents)

    def rerank(self, query, hits, books):
        if not hits:
            return []
        with self.lock:
            scores = self._scores(query, [books[h.bid].text for h in hits])
        ranked = [replace(h, reranker_score=s) for h, s in zip(hits, scores)]
        return sorted(ranked, key=lambda h: -h.reranker_score)

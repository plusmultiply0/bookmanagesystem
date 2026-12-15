import os
from typing import Literal

from pydantic import Field, model_validator
from dotenv import dotenv_values

from embeddings.config import BACKEND_DIR
from services.rag_config import EnvConfig


INDEX_PATH = BACKEND_DIR / (os.getenv("BM25_INDEX_PATH") or
                            dotenv_values(BACKEND_DIR / ".env").get("BM25_INDEX_PATH") or
                            "data/retrieval/bm25.json")
RERANKER_REVISION = "2cfc18c9415c912f9d8155881c133215df768a70"


class RetrievalConfig(EnvConfig):
    hybrid_search_enabled: bool = False
    hybrid_bm25_top_k: int = Field(20, ge=1, le=500)
    hybrid_vector_top_k: int = Field(20, ge=1, le=500)
    hybrid_fusion_top_k: int = Field(15, ge=1, le=500)
    hybrid_rrf_k: int = Field(60, ge=1, le=10000)
    bm25_weight: float = Field(1, gt=0, le=100)
    vector_weight: float = Field(1, gt=0, le=100)
    reranker_enabled: bool = False
    reranker_model: Literal["BAAI/bge-reranker-base"] = "BAAI/bge-reranker-base"
    reranker_device: Literal["auto", "cuda", "cpu"] = "auto"
    reranker_batch_size: int = Field(2, ge=1, le=64)
    reranker_max_length: int = Field(256, ge=32, le=512)
    reranker_top_k: int = Field(5, ge=1, le=50)
    hybrid_cache_enabled: bool = True
    hybrid_cache_ttl: int = Field(600, ge=1, le=86400)

    @model_validator(mode="after")
    def validate_window(self):
        if self.reranker_top_k > self.hybrid_fusion_top_k:
            raise ValueError("重排返回数不能超过融合候选数")
        return self

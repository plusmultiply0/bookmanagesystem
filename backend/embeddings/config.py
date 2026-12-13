import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = "BAAI/bge-small-zh-v1.5"
# 固定默认模型版本，保证增量更新时新旧向量来自同一份权重。
BGE_REVISION = "7999e1d3359715c523056ef9478215996d62a620"


@dataclass(frozen=True)
class EmbeddingConfig:
    model: str = DEFAULT_MODEL
    device: str = "auto"
    batch_size: int = 8
    model_dir: Path = BACKEND_DIR / "data/models"
    index_path: Path = BACKEND_DIR / "data/embeddings/books.npz"

    def __post_init__(self):
        if not self.model:
            raise ValueError("EMBEDDING_MODEL 不能为空")
        if self.device not in {"auto", "cpu", "cuda"}:
            raise ValueError("EMBEDDING_DEVICE 必须是 auto、cpu 或 cuda")
        if self.batch_size < 1:
            raise ValueError("EMBEDDING_BATCH_SIZE 必须为正整数")
        if self.index_path.suffix != ".npz":
            raise ValueError("EMBEDDING_INDEX_PATH 必须以 .npz 结尾")

    @property
    def model_key(self) -> str:
        return f"{self.model}@{BGE_REVISION}" if self.model == DEFAULT_MODEL else self.model

    @classmethod
    def from_env(cls) -> "EmbeddingConfig":
        load_dotenv(BACKEND_DIR / ".env")
        try:
            batch_size = int(os.getenv("EMBEDDING_BATCH_SIZE", "8"))
        except ValueError as error:
            raise ValueError("EMBEDDING_BATCH_SIZE 必须为正整数") from error
        return cls(
            model=os.getenv("EMBEDDING_MODEL", DEFAULT_MODEL).strip(),
            device=os.getenv("EMBEDDING_DEVICE", "auto").strip().lower(),
            batch_size=batch_size,
            model_dir=BACKEND_DIR / os.getenv("EMBEDDING_MODEL_DIR", "data/models"),
            index_path=BACKEND_DIR / os.getenv("EMBEDDING_INDEX_PATH", "data/embeddings/books.npz"),
        )

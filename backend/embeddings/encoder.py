"""延迟加载模型，只有需要生成新向量时才初始化推理设备。"""

import logging
from pathlib import Path

import numpy as np

from .config import BGE_REVISION, DEFAULT_MODEL, EmbeddingConfig


logger = logging.getLogger(__name__)
BGE_QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："


def select_device(requested: str) -> str:
    if requested == "cpu":
        return "cpu"

    import torch

    try:
        if torch.cuda.is_available():
            # 驱动可见并不保证 CUDA 上下文能初始化成功。
            torch.cuda.init()
            return "cuda"
    except (RuntimeError, OSError, AssertionError, torch.cuda.DeferredCudaCallError) as error:
        if requested == "cuda":
            raise RuntimeError(f"无法初始化 CUDA：{error}") from error
        logger.warning("CUDA 检测失败，改用 CPU：%s", error)
        return "cpu"
    if requested == "cuda":
        raise RuntimeError("CUDA 不可用，请检查驱动和 PyTorch，或设置 EMBEDDING_DEVICE=auto")
    logger.info("CUDA 不可用，使用 CPU")
    return "cpu"


def _model_source(config: EmbeddingConfig) -> str:
    if config.model != DEFAULT_MODEL:
        return config.model

    from huggingface_hub import hf_hub_download

    # 按固定版本逐个检查缓存。首次下载中断可续传，文件齐全后无需联网。
    def download(filename: str) -> str:
        return hf_hub_download(
            config.model, filename, revision=BGE_REVISION, cache_dir=config.model_dir
        )

    root = Path(download("config.json")).parent
    for filename in (
        "1_Pooling/config.json", "config_sentence_transformers.json", "modules.json",
        "sentence_bert_config.json", "special_tokens_map.json", "tokenizer.json",
        "tokenizer_config.json", "vocab.txt", "model.safetensors",
    ):
        if not (root / filename).is_file():
            download(filename)
    return str(root)


def _load_model(config: EmbeddingConfig, device: str):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        _model_source(config),
        device=device,
        cache_folder=str(config.model_dir),
        local_files_only=config.model == DEFAULT_MODEL,
    )


class EmbeddingEncoder:
    def __init__(self, config: EmbeddingConfig):
        self.config = config
        self.device: str | None = None
        self._model = None

    def _encode(self, texts: list[str]) -> np.ndarray:
        if self._model is None:
            self._model = _load_model(self.config, self.device)
        return self._model.encode(
            texts,
            batch_size=self.config.batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )

    def encode(self, texts: list[str]) -> np.ndarray:
        if self.device is None:
            self.device = select_device(self.config.device)
        try:
            return self._encode(texts)
        except (RuntimeError, AssertionError) as error:
            if self.config.device != "auto" or self.device != "cuda":
                raise
            # CUDA 初始化、内核或显存可能在首次实际推理时才报错。
            logger.warning("GPU 推理失败，改用 CPU 重试：%s", error)
            self._model = None
            self.device = "cpu"
        # 在异常处理块外重新加载，释放失败调用持有的张量，也避免重复重试。
        return self._encode(texts)

    def encode_query(self, query: str) -> np.ndarray:
        query = query.strip()
        if not query:
            raise ValueError("搜索内容不能为空")
        if self.config.model == DEFAULT_MODEL:
            query = BGE_QUERY_PREFIX + query
        return self.encode([query])[0]

"""显式下载固定版本模型，完成后校验所有文件，线上检索不会自动下载。"""

from hashlib import sha256
from huggingface_hub import hf_hub_download

from embeddings.config import BACKEND_DIR
from retrieval.config import RERANKER_REVISION, RetrievalConfig
from retrieval.reranker import MODEL_DIR


FILES = {
    "config.json": "289adf7ada1eb6b4afa7589a48a032d45a076cf2e46dcdb3b4cabc33be14f708",
    "special_tokens_map.json": "d5469a60db23249c7f8945013d78df30b44b6bf686c6bb4740f4223f77b1b535",
    "tokenizer_config.json": "a1d6bc8734a6f635dc158508bef000f8e2e5a759c7d92f984b2c86e5ff53425b",
    "tokenizer.json": "9eb652ac4e40cc093272bbbe0f55d521cf67570060227109b5cdc20945a4489e",
    "model.safetensors": "ced967c45fd1902eb92716c9ceeca7c95a936770ea9db611f5a841b926e33fbd",
}


def checksum(path):
    digest = sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    model = RetrievalConfig.from_env().reranker_model
    for name, expected in FILES.items():
        target = MODEL_DIR / name
        if not target.is_file() or checksum(target) != expected:
            hf_hub_download(model, name, revision=RERANKER_REVISION,
                            cache_dir=BACKEND_DIR / "data/models", force_download=target.exists())
            if checksum(target) != expected:
                raise ValueError(f"{name} SHA256 校验失败")
        print("已校验", name)


if __name__ == "__main__":
    main()

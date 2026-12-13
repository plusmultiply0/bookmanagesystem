"""按图书 bid 增量构建本地向量索引。"""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile
from zlib import error as ZlibError

import numpy as np


FORMAT_VERSION = 1


def text_hash(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def _normalize(rows: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(rows, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms == 0).any():
        raise ValueError("向量不能为零或包含非有限值")
    return rows / norms


@dataclass(frozen=True)
class BuildStats:
    encoded: int
    reused: int
    removed: int


@dataclass(frozen=True)
class BookIndex:
    model_name: str
    ids: np.ndarray
    hashes: np.ndarray
    vectors: np.ndarray

    def __post_init__(self) -> None:
        count = self.ids.size
        if (
            self.ids.shape != (count,)
            or self.ids.dtype != np.int64
            or (self.ids[1:] <= self.ids[:-1]).any()
            or self.hashes.shape != (count,)
            or self.hashes.dtype != np.dtype("U64")
            or self.vectors.ndim != 2
            or self.vectors.shape[0] != count
            or self.vectors.dtype != np.float32
            or not np.allclose(np.linalg.norm(self.vectors, axis=1), 1.0)
        ):
            raise ValueError("索引中的图书编号、摘要或向量无效，请重建索引")

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # 写到同一目录，关闭文件后再替换，避免中途失败损坏原索引。
        temp = NamedTemporaryFile(dir=path.parent, delete=False)
        try:
            with temp:
                np.savez_compressed(
                    temp,
                    version=FORMAT_VERSION,
                    model_name=self.model_name,
                    ids=self.ids,
                    hashes=self.hashes,
                    vectors=self.vectors,
                )
            Path(temp.name).replace(path)
        finally:
            Path(temp.name).unlink(missing_ok=True)

    @classmethod
    def load(cls, path: Path, model_name: str) -> "BookIndex":
        try:
            with np.load(path, allow_pickle=False) as data:
                version = data["version"].item()
                stored_model = data["model_name"].item()
                ids, hashes, vectors = data["ids"], data["hashes"], data["vectors"]
        except (BadZipFile, ZlibError, EOFError, KeyError, AttributeError, TypeError, ValueError) as error:
            raise ValueError("向量索引损坏，请重建索引") from error
        if version != FORMAT_VERSION or stored_model != model_name:
            raise ValueError("索引格式或向量模型不匹配，请重建索引")
        return cls(model_name, ids, hashes, vectors)

    def search(self, vector: np.ndarray, top_k: int) -> list[tuple[int, float]]:
        if not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k 必须为正整数")
        if not self.ids.size:
            return []
        query = np.asarray(vector, dtype=np.float32)
        if query.shape != (self.vectors.shape[1],):
            raise ValueError("查询向量维度与索引不匹配")
        scores = np.clip(self.vectors @ _normalize(query[None, :])[0], -1, 1)
        # 索引按 bid 升序存储，相同分数保持该顺序。
        order = np.argsort(-scores, kind="stable")[:top_k]
        return [(int(self.ids[i]), float(scores[i])) for i in order]


def build_index(
    texts: dict[int, str],
    model_name: str,
    encode: Callable[[list[str]], np.ndarray],
    previous: BookIndex | None = None,
) -> tuple[BookIndex, BuildStats]:
    if previous is not None and previous.model_name != model_name:
        raise ValueError("向量模型已更换，请重建索引")

    bids = sorted(texts)
    hashes = np.array([text_hash(texts[bid]) for bid in bids], dtype="U64")
    old = {} if previous is None else {int(bid): i for i, bid in enumerate(previous.ids)}
    changed = []
    reused = {}
    for i, bid in enumerate(bids):
        if previous is not None and bid in old and hashes[i] == previous.hashes[old[bid]]:
            reused[i] = old[bid]
        else:
            changed.append(i)

    dimension = previous.vectors.shape[1] if previous is not None else 0
    if changed:
        encoded = np.asarray(encode([texts[bids[i]] for i in changed]), dtype=np.float32)
        if encoded.ndim != 2 or len(encoded) != len(changed):
            raise ValueError("模型返回的向量数量与待编码图书数量不匹配")
        if dimension and encoded.shape[1] != dimension:
            raise ValueError("模型返回的向量维度已变化，请重建索引")
        dimension = encoded.shape[1]

    vectors = np.empty((len(bids), dimension), dtype=np.float32)
    if changed:
        vectors[changed] = _normalize(encoded)
    if previous is not None and reused:
        vectors[list(reused)] = previous.vectors[list(reused.values())]

    index = BookIndex(model_name, np.array(bids, dtype=np.int64), hashes, vectors)
    stats = BuildStats(len(changed), len(reused), len(old.keys() - texts.keys()))
    return index, stats

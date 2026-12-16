"""用同一份正式馆藏快照检查、构建、校验和发布向量与 BM25 索引。"""

from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory

from filelock import FileLock

from embeddings.books import load_books
from embeddings.config import EmbeddingConfig
from embeddings.encoder import EmbeddingEncoder
from embeddings.index import BookIndex, build_index, text_hash
from retrieval.bm25_index import BM25Index
from retrieval.config import INDEX_PATH


@dataclass
class Coverage:
    name: str
    total: int
    missing: set
    stale: set
    extra: set
    error: str = ""

    @property
    def healthy(self):
        return not (self.error or self.missing or self.stale or self.extra)

    @property
    def matched(self):
        return self.total - len(self.missing) - len(self.stale)

    def describe(self):
        pct = 100 * self.matched / self.total if self.total else 100
        line = f"{self.name} 有效覆盖 {self.matched}/{self.total} ({pct:.2f}%)"
        for label, ids in (("缺失", self.missing), ("过期", self.stale), ("多余", self.extra)):
            line += f"，{label} {len(ids)}"
            if ids:
                line += "（bid " + ", ".join(map(str, sorted(ids)[:8])) + ("…" if len(ids) > 8 else "") + "）"
        return line + (f"，{self.error}" if self.error else "")


def compare(name, expected, actual, error=""):
    return Coverage(name, len(expected), expected.keys() - actual.keys(),
                    {i for i in expected.keys() & actual.keys() if expected[i] != actual[i]},
                    actual.keys() - expected.keys(), error)


def _inspect(name, path, loader, expected):
    try:
        index = loader(path)
    except FileNotFoundError:
        return None, compare(name, expected, {}, "尚未构建")
    except (ValueError, TypeError, IndexError) as exc:
        return None, compare(name, expected, {}, f"无法校验，请使用 --rebuild。{exc}")
    hashes = (dict(zip(index.ids.tolist(), index.hashes.tolist()))
              if isinstance(index, BookIndex) else index.hashes)
    return index, compare(name, expected, hashes)


def _texts(books):
    return {book.bid: text for book in books if (text := book.text)}


def _signature(path):
    try:
        stat = path.stat()
        return stat.st_ino, stat.st_mtime_ns, stat.st_size
    except FileNotFoundError:
        return None


def _publish(updates, targets, signatures, emit, automatic):
    # 先备份当前版本的两份文件。每份新文件均在目标目录所在卷内完成替换。
    if any(_signature(p) != signatures[p] for p in targets):
        raise RuntimeError("构建时索引已被其他进程修改，请重新同步")
    backups = {}
    if any(signatures.values()):
        # 自动同步只保留上一个版本，避免每次编辑都永久增加一份完整备份。
        folder = "auto" if automatic else datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        root = targets[1].parent / "backups" / folder
        root.mkdir(parents=True, exist_ok=automatic)
        for path in targets:
            if signatures[path]:
                backups[path] = Path(copy2(path, root / path.name))
        emit(f"旧索引备份 {root}")
    installed = []
    try:
        for path, staged in updates.items():
            staged.replace(path)
            installed.append(path)
    except OSError:
        for path in reversed(installed):
            if path in backups:
                staged = updates[path]
                copy2(backups[path], staged)
                staged.replace(path)
            else:
                path.unlink(missing_ok=True)
        raise


def maintain(*, check=False, dry_run=False, rebuild=False, emit=print, automatic=False, search=None):
    """检查返回当前健康状态，预览返回成功，构建失败时抛出异常。"""
    config = search.config if search is not None else EmbeddingConfig.from_env()
    if check or dry_run:
        return _sync(config, check, dry_run, rebuild, emit, automatic, search)
    # Web 多进程及手动同步共享发布锁。进程异常终止后系统会释放文件锁。
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(str(INDEX_PATH) + ".lock", timeout=60):
        return _sync(config, check, dry_run, rebuild, emit, automatic, search)


def _snapshot(config):
    books = load_books()
    texts = _texts(books)
    expected = {bid: text_hash(text) for bid, text in texts.items()}

    def read_vector(path):
        return BookIndex.load(path, config.model_key)

    old, vector = _inspect("向量", config.index_path, read_vector, expected)
    previous_bm25, lexical = _inspect("BM25", INDEX_PATH, BM25Index.load, expected)
    return books, texts, expected, old, vector, previous_bm25, lexical, read_vector


def inspect_indexes():
    """按正式馆藏文本的哈希核对两个索引，不实例化模型或写入文件。"""
    books, texts, _, _, vector, _, lexical, _ = _snapshot(EmbeddingConfig.from_env())

    def describe(coverage):
        error = ""
        if coverage.error:
            error = "尚未构建" if coverage.error == "尚未构建" else "索引文件无法校验，请核对模型或重建"
        return dict(matched=coverage.matched, missing=len(coverage.missing),
                    stale=len(coverage.stale), extra=len(coverage.extra), error=error)

    return dict(books=len(books), total=len(texts), healthy=vector.healthy and lexical.healthy,
                vector=describe(vector), bm25=describe(lexical),
                missing=len(vector.missing | lexical.missing), stale=len(vector.stale | lexical.stale),
                extra=len(vector.extra | lexical.extra))


def _sync(config, check, dry_run, rebuild, emit, automatic, search):
    vector_path, bm_path = config.index_path, INDEX_PATH
    targets = (vector_path, bm_path)
    signatures = {p: _signature(p) for p in targets}
    books, texts, expected, old, vector, previous_bm25, lexical, read_vector = _snapshot(config)
    emit(f"正式馆藏 {len(books)} 种，可检索 {len(texts)} 种，跳过空文本 {len(books)-len(texts)} 种")
    emit(vector.describe())
    emit(lexical.describe())
    healthy = vector.healthy and lexical.healthy
    if check:
        return healthy
    if not rebuild and old is None and signatures[vector_path]:
        raise ValueError("向量索引损坏或模型不匹配，请确认后使用 --rebuild")
    reused = 0 if rebuild else vector.matched
    update_bm25 = rebuild or not lexical.healthy
    bm_plan = "无需更新"
    if update_bm25:
        bm_reused = 0 if rebuild else lexical.matched
        bm_plan = f"分词 {len(texts)-bm_reused}，复用 {bm_reused}，更新全馆统计"
    emit(f"预计向量编码 {len(texts)-reused}，复用 {reused}，移除 {len(vector.extra)}。BM25 {bm_plan}。")
    if dry_run:
        emit("仅预览，未写入索引。")
        return True
    if healthy and not rebuild:
        emit("两份索引均已同步，无需写入。")
        return True

    with ExitStack() as stack:
        updates = {}

        def stage(path, index, loader, name):
            path.parent.mkdir(parents=True, exist_ok=True)
            folder = stack.enter_context(TemporaryDirectory(dir=path.parent))
            staged = Path(folder) / path.name
            index.save(staged)
            _, result = _inspect(name, staged, loader, expected)
            if not result.healthy:
                raise ValueError("新索引校验失败，未发布。" + result.describe())
            updates[path] = staged

        if rebuild or not vector.healthy:
            encoder = search.encoder if search is not None else EmbeddingEncoder(config)
            encode = search.encode_documents if search is not None else encoder.encode
            index, stats = build_index(texts, config.model_key, encode, None if rebuild else old)
            stage(vector_path, index, read_vector, "向量")
            emit(f"向量 {index.vectors.shape}，设备 {encoder.device or '无需加载'}，"
                 f"编码 {stats.encoded}，复用 {stats.reused}。")
        if update_bm25:
            bm25 = BM25Index.build(books, None if rebuild else previous_bm25)
            stage(bm_path, bm25, BM25Index.load, "BM25")
            emit(f"BM25 {len(bm25.hashes)} 种，版本 {bm25.version[:12]}。")
        if _texts(load_books()) != texts:
            raise RuntimeError("构建时正式书目发生变化，未发布，请重新同步")
        _publish(updates, targets, signatures, emit, automatic)
    emit(f"同步完成，两份索引均覆盖 {len(texts)} 种可检索书目。")
    return True

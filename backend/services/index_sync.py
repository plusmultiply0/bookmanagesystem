"""合并已经提交的馆藏变更，后台复用检索模型和统一索引维护流程。"""

import logging
from datetime import timedelta
from threading import Event, Lock, Thread


logger = logging.getLogger(__name__)
_lock = Lock()


def synchronize():
    # 基础借阅服务不依赖 torch、numpy 或 jieba。
    from flask import current_app
    from libraryms.index_monitor import automatic
    automatic(getattr(current_app.extensions.get("index_sync"), "backoff", 5))


class IndexSync:
    def __init__(self, app, delay=0.6, retry=5):
        self.app = app
        self.delay = delay
        self.retry = retry
        self.backoff = retry
        self.retry_at = None
        self.pending = Event()
        self.closed = Event()
        self.thread = Thread(target=self._run, name="catalog-index-sync", daemon=True)

    def stop(self):
        self.closed.set()
        self.pending.set()
        self.thread.join(timeout=10)

    def _run(self):
        while self.pending.wait():
            if self.closed.wait(self.delay):
                return
            # 取快照前清标记。构建期间再次提交的变更将触发下一轮。
            self.pending.clear()
            self.retry_at = None
            try:
                with self.app.app_context():
                    synchronize()
                self.backoff = self.retry
            except Exception as exc:
                from libraryms.operations import now
                # 已提交的业务请求不能因模型、磁盘或数据库暂时不可用而失败。
                logger.warning("自动同步检索索引失败 (%s)，%s 秒后重试。"
                               "可运行 python -m scripts.check_indexes 检查。", type(exc).__name__, self.backoff)
                self.retry_at = now() + timedelta(seconds=self.backoff)
                self.pending.wait(self.backoff)
                self.pending.set()
                self.backoff = min(self.backoff * 2, 300)


def request_sync(app):
    """每个应用进程仅创建一个工作线程，Web 请求只发送信号。"""
    if not app.config.get("INDEX_AUTO_SYNC"):
        return
    try:
        with _lock:
            worker = app.extensions.get("index_sync")
            if worker is None:
                worker = IndexSync(app)
                worker.thread.start()
                app.extensions["index_sync"] = worker
            worker.pending.set()
    except Exception:
        logger.exception("启动索引同步失败，请检查线程资源并运行 python -m scripts.rebuild_indexes")


def stop_sync(app):
    with _lock:
        worker = app.extensions.pop("index_sync", None)
    if worker:
        worker.stop()
    manual = app.extensions.pop("admin_index_task", None)
    if manual and manual.is_alive():
        manual.join(timeout=10)

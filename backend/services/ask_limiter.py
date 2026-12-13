"""限制单进程问答开销，不占用其他搜索接口的配额。"""

from collections import deque
from contextlib import contextmanager
from math import ceil
from threading import Lock
from time import monotonic


class AskBusy(Exception):
    def __init__(self, retry_after: int):
        self.retry_after = retry_after
        super().__init__("问答请求过多")


class AskLimiter:
    def __init__(self, per_minute: int = 10, concurrency: int = 2):
        self.per_minute = per_minute
        self.concurrency = concurrency
        self._lock = Lock()
        self._active = 0
        self._requests = deque()

    @contextmanager
    def slot(self, client: str):
        with self._lock:
            now = monotonic()
            while self._requests and self._requests[0][0] <= now - 60:
                self._requests.popleft()
            previous = [t for t, host in self._requests if host == client]
            if len(previous) >= self.per_minute:
                raise AskBusy(max(1, ceil(previous[0] + 60 - now)))
            if self._active >= self.concurrency:
                raise AskBusy(2)
            self._requests.append((now, client))
            self._active += 1
        try:
            yield
        finally:
            with self._lock:
                self._active -= 1

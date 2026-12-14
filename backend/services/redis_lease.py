"""定时续租。仅在持有并发名额或会话锁时运行，进程异常退出后由 Redis 回收。"""

from contextlib import contextmanager
from threading import Event, Thread

from services.redis_backend import RedisUnavailable


@contextmanager
def renewing(ttl, refresh, release):
    stopped = Event()
    lost = Event()

    def loop():
        while not stopped.wait(ttl / 3):
            try:
                if refresh():
                    continue
            except RedisUnavailable:
                pass
            lost.set()
            break

    thread = Thread(target=loop, name="redis-lease", daemon=True)
    thread.start()
    try:
        yield lost
    finally:
        stopped.set()
        # 续租脚本只更新现存且属于本请求的凭据，迟到的刷新不能重建租约。
        thread.join(timeout=0.2)
        try:
            release()
        except RedisUnavailable:
            pass

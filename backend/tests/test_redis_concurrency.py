import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import ExitStack
from multiprocessing import get_context
from threading import Barrier

from redis_fixture import LiveRedis
from schemas.conversation import ChatRequest, Turn
from services.ask_limiter import AskBusy, AskLimiter
from services.chat_service import ChatService
from services.conversation_service import ConversationError
from services.rag_config import ChatConfig
from services.redis_backend import RedisBackend


def other_worker(config, key):
    backend = RedisBackend(config)
    try:
        service = ChatService(ChatConfig(), object(), backend)
        answer = service.history("guest", key).turns[0].answer
        try:
            with service.reserve("guest", ChatRequest(question="追问", conversation_id=key)):
                lock = 200
        except ConversationError as error:
            lock = error.status
        try:
            with AskLimiter(concurrency=1, backend=backend).slot("client2"):
                quota = 200
        except AskBusy:
            quota = 429
        return answer, lock, quota
    finally:
        backend.close()


class ConcurrencyTests(LiveRedis):
    def test_real_process_can_resume_after_renewal_and_release(self):
        service = ChatService(ChatConfig(), object(), self.first)
        with service.reserve("guest", ChatRequest(question="1")) as (history, save):
            save(Turn(question="1", answer="原回答", sources=[]))
        key = history.conversation_id
        limiter = AskLimiter(concurrency=1, backend=self.first)
        with ProcessPoolExecutor(1, mp_context=get_context("spawn")) as pool:
            with limiter.slot("client1"), service.reserve("guest", ChatRequest(question="2", conversation_id=key)):
                time.sleep(self.first.config.redis_lease_ttl + 0.2)
                result = pool.submit(other_worker, self.first.config, key).result(timeout=30)
                self.assertEqual(result, ("原回答", 409, 429))
            result = pool.submit(other_worker, self.first.config, key).result(timeout=30)
            self.assertEqual(result, ("原回答", 200, 200))

    def test_eight_simultaneous_requests_share_only_two_slots(self):
        workers = [AskLimiter(concurrency=2, backend=db) for db in (self.first, self.second)]
        start, release = Barrier(8, timeout=10), Barrier(8, timeout=10)

        def request(i):
            start.wait()
            with ExitStack() as stack:
                try:
                    stack.enter_context(workers[i % 2].slot(str(i)))
                    ok = True
                except AskBusy:
                    ok = False
                release.wait()
                return ok

        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(request, range(8))), 2)
        self.assertEqual(self.first.call("zcard", self.first.key("active")), 0)

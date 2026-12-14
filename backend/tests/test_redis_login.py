from concurrent.futures import ThreadPoolExecutor

from redis_fixture import LiveRedis
from services.login_guard import LoginGuard, LoginLimited


class RedisLoginTests(LiveRedis):
    def test_shared_challenge_ticket_and_cooldown(self):
        first, second = LoginGuard(self.first), LoginGuard(self.second)
        subject = ("reader", False)
        challenge = first.issue(subject, 312)
        with ThreadPoolExecutor(2) as pool:
            tickets = list(pool.map(lambda g: g.verify(subject, challenge, 312), (first, second)))
            self.assertEqual(tickets.count(None), 1)
            ticket = next(filter(bool, tickets))
            self.assertEqual(sum(pool.map(lambda g: g.consume(subject, ticket), (first, second))), 1)
        self.assertEqual(first.failed("client", subject), 2)
        self.assertEqual(second.failed("client", subject), 1)
        with self.assertRaises(LoginLimited):
            first.failed("client", subject)
        with self.assertRaises(LoginLimited):
            second.check("client", "login", subject)
        second.check("client", "login", ("reader", True))

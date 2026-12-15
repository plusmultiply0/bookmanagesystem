"""按时间推进模拟，借阅、待审和归还共用一份独立库存。"""

from collections import Counter, defaultdict
from datetime import timedelta
from heapq import heappop, heappush
from itertools import count
from random import Random

from .inputs import CUTOFF, due_date, overdue, visits


class Simulation:
    def __init__(self, books, users, seed, batch):
        self.books, self.users = books, users
        self.rng = Random(f"actions-{seed}")
        self.batch = batch
        self.events = []
        self.queue = []
        self.serial = count()
        self.stock = {code: b["number"] for code, b in books.items()}
        self.active = defaultdict(dict)
        self.saved = defaultdict(dict)
        self.borrowed = set()
        self.views = Counter()
        self.popular = Counter()
        self.available = defaultdict(list)
        self.arrivals = sorted((b["available_on"], code) for code, b in books.items() if not b["cold"])
        self.arrived = []
        self.weights = {}
        for when, uid in visits(users, seed):
            self.schedule(when, self.visit, uid)

    def schedule(self, when, callback, *args):
        if when < CUTOFF:
            heappush(self.queue, (when, next(self.serial), callback, args))

    def run(self):
        while self.queue:
            when, _, callback, args = heappop(self.queue)
            callback(when, *args)
        return self.events

    def emit(self, when, uid, sid, source, action, **details):
        self.events.append(dict(batch_id=self.batch, event_id=len(self.events) + 1,
                                session_id=sid, user_id=uid, time=when.isoformat(),
                                timestamp_ms=int(when.timestamp()) * 1000,
                                action=action, source=source, **details))

    def update_shelves(self, day):
        while len(self.arrived) < len(self.arrivals):
            arrival, code = self.arrivals[len(self.arrived)]
            if arrival > day:
                break
            self.arrived.append(code)
            self.available[self.books[code]["type"]].append(code)
            # 每种书入馆时固定其热度，不读取真实读者或未来借阅数据。
            self.weights[code] = (self.rng.random() + 0.015) ** -0.95

    def choose_book(self, user, day):
        main, secondary = user["primary"], user["secondary"]
        change = next((c for c in reversed(user["changes"]) if c["from"] <= day), None)
        roll = self.rng.random()
        if change and roll < 0.1:
            preferred = [change["category"]]
        elif roll < user["primary_weight"]:
            preferred = main
        elif roll < user["primary_weight"] + 0.2:
            preferred = secondary
        else:
            preferred = [k for k in self.available if k not in main + secondary]
        choices = [k for k in preferred if k in self.available] or list(self.available)
        category = self.rng.choices(choices, weights=[len(self.available[k]) ** 0.6 for k in choices])[0]
        codes = self.available[category]
        return self.rng.choices(codes, weights=[self.weights[c] for c in codes])[0]

    def discovery(self, when, uid, sid):
        """记录检索命中和实际展示的第一页，详情点击只能来自该页。"""
        day = when.date().isoformat()
        self.update_shelves(day)
        rng = self.rng
        anchor = self.choose_book(self.users[uid], day)
        book = self.books[anchor]
        roll = rng.random()
        if roll < 0.65:
            source = "search"
            field = rng.choices(["name", "author", "type", "publish"], [30, 20, 38, 12])[0]
            query = book[field]
            if field == "name":
                size = min(len(query), rng.randint(2, 4))
                start = rng.randint(0, len(query) - size)
                query = query[start:start + size].strip() or query
            matches = [c for c in self.arrived if query in self.books[c][field]]
            self.emit(when, uid, sid, source, "search", field=field, query=query, results=matches)
        elif roll < 0.73 and self.saved[uid]:
            return "favorites", list(reversed(self.saved[uid]))[:12]
        elif roll < 0.81:
            return "new", self.arrived[-12:][::-1]
        elif roll < 0.88 and self.popular:
            return "popular", [c for c, _ in self.popular.most_common(12)]
        else:
            source = "category"
            matches = self.available[book["type"]]
        # 加权不放回抽取曝光书目，保留发起这次访问的目标书。
        others = [c for c in matches if c != anchor]
        others.sort(key=lambda c: rng.expovariate(self.weights[c]))
        return source, [anchor] + others[:11]

    def visit(self, when, uid):
        sid = f"S{len(self.events) + 1:06d}"
        source, results = self.discovery(when, uid, sid)
        self.emit(when, uid, sid, source, "impression", results=results)
        if self.rng.random() < 0.06:
            return
        size = min(len(results), self.rng.randint(1, 5))
        selected = [results[0]] + self.rng.sample(results[1:], size - 1)
        for code in selected:
            when += timedelta(seconds=self.rng.randint(20, 120))
            self.schedule(when, self.view, uid, sid, source, code)

    def view(self, when, uid, sid, source, code):
        self.emit(when, uid, sid, source, "view", isbn=code)
        self.views[uid, code] += 1
        affinity = self.books[code]["type"] in self.users[uid]["primary"]
        saved = code in self.saved[uid]
        if saved and self.rng.random() < 0.14:
            del self.saved[uid][code]
            self.emit(when, uid, sid, source, "uncollect", isbn=code)
        elif not saved and self.rng.random() < (0.09 if affinity else 0.045):
            self.saved[uid][code] = True
            self.emit(when, uid, sid, source, "collect", isbn=code)
        chance = 0.105 if affinity else 0.052
        if saved or self.views[uid, code] > 1:
            chance += 0.06
        if (uid, code) not in self.borrowed and self.rng.random() < chance:
            self.borrow(when, uid, sid, source, code)

    def borrow(self, when, uid, sid, source, code):
        active = self.active[uid]
        reason = None
        if self.stock[code] == 0:
            reason = "out_of_stock"
        elif len(active) >= 5:
            reason = "limit"
        elif any(overdue(start, when) for start in active.values()):
            reason = "overdue"
        if reason:
            self.emit(when, uid, sid, source, "borrow_rejected", isbn=code, reason=reason)
            return

        self.stock[code] -= 1
        self.borrowed.add((uid, code))
        self.popular[code] += 1
        active[code] = when
        loan = f"L{len(self.borrowed):05d}"
        self.emit(when, uid, sid, source, "borrow", isbn=code, loan_id=loan,
                  due=due_date(when.date()).isoformat(), remaining=self.stock[code])
        days = self.rng.randint(33, 45) if self.rng.random() < 0.08 else self.rng.randint(7, 28)
        request = when + timedelta(days=days, minutes=self.rng.randint(-60, 60))
        self.schedule(request, self.request_return, uid, code, loan)

    def request_return(self, when, uid, code, loan):
        self.emit(when, uid, "R" + loan, "returns", "return_request", isbn=code, loan_id=loan)
        delay = timedelta(minutes=self.rng.randint(20, 48 * 60))
        self.schedule(when + delay, self.approve_return, uid, code, loan)

    def approve_return(self, when, uid, code, loan):
        del self.active[uid][code]
        self.stock[code] += 1
        self.emit(when, uid, "R" + loan, "returns", "return_approved",
                  isbn=code, loan_id=loan, remaining=self.stock[code])

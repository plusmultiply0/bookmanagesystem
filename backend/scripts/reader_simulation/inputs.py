"""创建模拟馆藏、分组读者和访问日程。"""

import calendar
import os
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from random import Random
from unittest.mock import patch

from scripts.book_import.preview import isbn13, key

ZONE = timezone(timedelta(hours=8))
START = date(2024, 12, 15)
END = date(2026, 12, 14)
DAYS = (END - START).days + 1
CUTOFF = datetime(2026, 12, 15, tzinfo=ZONE)
BOOK_FIELDS = ("isbn", "name", "author", "publish", "type", "pubdate", "number")
GROUPS = {
    "文学爱好者": (20, ["文学", "传记", "爱情", "艺术"]),
    "技术学习者": (20, ["计算机", "编程", "互联网", "科学技术"]),
    "经管读者": (15, ["经济", "管理", "理财", "创业"]),
    "历史人文读者": (15, ["历史", "社会文化", "哲学宗教", "政治军事"]),
    "休闲读者": (20, ["推理", "悬疑", "科幻", "武侠", "漫画"]),
    "兴趣广泛者": (10, []),
}
ACTIVITY = {"活跃": (15, 6), "普通": (60, 2), "低频": (20, 0.5), "冷启动": (5, 0)}
STAGE_USERS = {1: 100, 2: 500}
STAGE_NAMES = {1: "第一阶段", 2: "第二阶段"}


def seed_catalog(*, include_details=False):
    """即使原应用已绑定其他数据库，建表和预置命令也仅在单独的内存库运行。"""
    from flask import Flask
    with patch.dict(os.environ, DATABASE_URL="sqlite://"):
        from libraryms import app, book_seed, db
        from libraryms.models import bookitem

    if not book_seed.BOOKS_FILE.is_file():
        raise FileNotFoundError("缺少 books.json，请准备本地初始化文件，或用 --catalog 指定馆藏快照")
    sandbox = Flask(__name__)
    sandbox.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
    db.init_app(sandbox)
    sandbox.cli.add_command(app.cli.commands["build"])
    with sandbox.app_context():
        if str(db.engine.url) != "sqlite://":
            raise RuntimeError("只允许使用内存数据库")
        db.create_all()
        result = sandbox.test_cli_runner().invoke(args=["build"])
        if result.exit_code:
            raise RuntimeError(result.output) from result.exception
        fields = BOOK_FIELDS + ("intro", "price") if include_details else BOOK_FIELDS
        return [{k: getattr(book, k) for k in fields} for book in bookitem.query.order_by(bookitem.bid)]


def publication(value):
    parts = [int(v) for v in value.split("-")]
    if len(parts) == 1:
        return date(parts[0], 12, 31)
    if len(parts) == 2:
        parts.append(calendar.monthrange(*parts)[1])
    return date(*parts)


def due_date(day):
    year, month = day.year + day.month // 12, day.month % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def overdue(start, end):
    # 与前端 Math.round(天数) > 31 一致，避免 Python 采用偶数舍入。
    return end - start >= timedelta(days=31, hours=12)


def prepare_catalog(rows, seed, cold_count=42):
    rng = Random(f"catalog-{seed}")
    books, names = {}, set()
    groups = defaultdict(list)
    for row in sorted(rows, key=lambda r: r["isbn"]):
        book = {k: row[k] for k in BOOK_FIELDS}
        code, name = book["isbn"], key(book["name"])
        if not code or not name or isbn13(code) != code or code in books or name in names:
            raise ValueError(f"书号或书名无效或重复 {code}")
        if type(book["number"]) is not int or book["number"] < 0:
            raise ValueError(f"库存无效 {code}")
        if any(not isinstance(book[k], str) or not book[k].strip() for k in BOOK_FIELDS[:-1]):
            raise ValueError(f"缺少书目字段 {code}")
        published = publication(book["pubdate"])
        if published > END:
            raise ValueError(f"出版时间晚于模拟截止日 {code}")
        book["published_on"] = published.isoformat()
        books[code] = book
        names.add(name)
        groups[book["type"]].append(code)
    if not 0 <= cold_count < len(books):
        raise ValueError("书目数量必须多于预留的冷启动书目")
    # 按各分类实际占比分配，最大余数法保证总数不变。
    quotas = {k: len(v) * cold_count // len(books) for k, v in groups.items()}
    order = sorted(groups, key=lambda k: -(len(groups[k]) * cold_count % len(books)))
    for k in order[:cold_count - sum(quotas.values())]:
        quotas[k] += 1
    cold = {isbn for k, group in groups.items() for isbn in rng.sample(group, quotas[k])}
    for code, book in books.items():
        arrival = START + timedelta(days=rng.randint(-365, 180))
        book["cold"] = code in cold
        book["available_on"] = END.isoformat() if book["cold"] else max(
            book["published_on"], arrival.isoformat())
    if not any(not b["cold"] and b["available_on"] <= START.isoformat() for b in books.values()):
        raise ValueError("起始日没有可浏览的图书")
    return books


def assignments(rng, stage):
    # 每百人按同一比例独立洗牌。扩容时前一百人的画像和注册时间保持原样。
    for _ in range(STAGE_USERS[stage] // 100):
        groups = [group for group, (count, _) in GROUPS.items() for _ in range(count)]
        levels = [level for level, (count, _) in ACTIVITY.items() for _ in range(count)]
        rng.shuffle(groups)
        rng.shuffle(levels)
        yield from zip(groups, levels)


def prepare_users(books, seed, *, stage=1):
    rng = Random(f"users-{seed}")
    categories = sorted({b["type"] for b in books.values() if not b["cold"]})
    users = {}
    for n, (group, level) in enumerate(assignments(rng, stage), 1):
        uid = f"sim_{n:04d}"
        cold = level == "冷启动"
        joined = END - timedelta(days=rng.randrange(7)) if cold else START + timedelta(days=rng.randrange(121))
        primary = [k for k in GROUPS[group][1] if k in categories]
        if not primary:
            primary = rng.sample(categories, min(5, len(categories)))
        other = [k for k in categories if k not in primary]
        secondary = rng.sample(other, min(3, len(other)))
        weight = 0.45 if group == "兴趣广泛者" else 0.7
        changes = []
        for q in range(1, 8):
            day = date(2025 + q // 4, 1 + (q % 4) * 3, 1)
            if not cold and day > joined and other and rng.random() < 0.25:
                changes.append({"from": day.isoformat(), "category": rng.choice(other)})
        users[uid] = dict(user_id=uid, group=group, activity=level, registered_on=joined.isoformat(),
                          primary=primary, secondary=secondary, primary_weight=weight, changes=changes)
    return users


def visits(users, seed):
    rng = Random(f"schedule-{seed}")
    for uid, user in users.items():
        monthly = ACTIVITY[user["activity"]][1]
        if not monthly:
            continue
        joined = date.fromisoformat(user["registered_on"])
        for offset in range((END - joined).days + 1):
            day = joined + timedelta(days=offset)
            prob = monthly / 30.44 * (1.45 if day.weekday() >= 5 else 0.82)
            if rng.random() < prob:
                hour = rng.randint(18, 22) if rng.random() < 0.58 else rng.randint(7, 17)
                yield datetime(day.year, day.month, day.day, hour, rng.randrange(60),
                               rng.randrange(60), tzinfo=ZONE), uid

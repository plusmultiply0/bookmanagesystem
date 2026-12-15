"""只从离线模拟批次取可观察信息，以北京时间划分 18/3/3 个月。"""

from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date
import json

from recommendation.events import Event, clean
from recommendation.profile import Book
from scripts.reader_simulation.__main__ import OUTPUT_ROOT, load_verified


START = date(2024, 12, 15)
VALIDATION = date(2026, 6, 15)
TEST = date(2026, 9, 15)
END = date(2026, 12, 15)


@dataclass
class Dataset:
    batch_id: str
    books: dict[str, Book]
    readers: dict[str, date]
    events: list[Event]
    cleaning: dict

    def partitions(self):
        return {
            "train": [e for e in self.events if START <= e.day < VALIDATION],
            "validation": [e for e in self.events if VALIDATION <= e.day < TEST],
            "test": [e for e in self.events if TEST <= e.day < END],
        }

    def summary(self):
        return {
            "batch": self.batch_id,
            "books": len(self.books),
            "users": len(self.readers),
            "inactive": len(set(self.readers) - {e.user_id for e in self.events}),
            "cleaning": self.cleaning,
            "partitions": {k: dict(Counter(e.action for e in rows)) for k, rows in self.partitions().items()},
        }


def load_stage2(folder=OUTPUT_ROOT / "stage2"):
    # 校验批次完整性、事件顺序和借还库存。禁止使用模拟器内置的兴趣画像或期末收藏。
    raw = load_verified(folder, expected_stage=2)
    books = {code: Book(b["type"], date.fromisoformat(b["available_on"]), b["number"],
                        b.get("author"), b.get("name"), b.get("publish"))
             for code, b in raw.books.items()}
    readers = {uid: date.fromisoformat(u["registered_on"]) for uid, u in raw.users.items()}
    events, stats = clean(raw.events, {key: b.available_on for key, b in books.items()}, readers)
    return Dataset(raw.manifest["batch_id"], books, readers, events, stats)


def export_splits(data):
    folder = OUTPUT_ROOT.parent / "recommendations" / data.batch_id
    folder.mkdir(exist_ok=True, parents=True)
    for name, rows in data.partitions().items():
        with (folder / (name + ".jsonl")).open("w", encoding="utf8") as out:
            for event in rows:
                out.write(json.dumps(asdict(event), ensure_ascii=False) + "\n")
    return folder

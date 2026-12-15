"""生成或离线核验两年模拟行为。第一阶段 100 名读者，第二阶段 500 名读者。"""

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .audit import replay
from .inputs import BOOK_FIELDS, STAGE_USERS, prepare_catalog, prepare_users, seed_catalog
from .report import render, summarize
from .simulation import Simulation

OUTPUT_ROOT = Path(__file__).resolve().parents[2] / "data" / "reader_simulation"
DEFAULT_OUTPUT = OUTPUT_ROOT / "stage1"
ARTIFACTS = ("catalog.json", "users.json", "events.jsonl", "loans.json",
             "state.json", "summary.json", "report.html")


def encode(data, *, compact=False):
    return (json.dumps(data, ensure_ascii=False, indent=None if compact else 2,
                       separators=(",", ":") if compact else None) + "\n").encode("utf8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def hashes(folder):
    return {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in ARTIFACTS}


def batch_identity(books, seed, stage):
    baseline = [{k: book[k] for k in BOOK_FIELDS} for book in books.values()]
    fingerprint = hashlib.sha256(encode(baseline)).hexdigest()
    return f"stage{stage}-v1-{seed}-{fingerprint[:12]}", fingerprint


def generate(rows, folder, seed, *, stage=1):
    if (folder / "manifest.json").exists() and read(folder / "manifest.json")["stage"] != stage:
        raise ValueError("该目录已有其他阶段的批次，请改用独立输出目录")
    books = prepare_catalog(rows, seed)
    users = prepare_users(books, seed, stage=stage)
    batch, fingerprint = batch_identity(books, seed, stage)
    sim = Simulation(books, users, seed, batch)
    events = sim.run()
    loans, state = replay(books, users, events, batch)
    if sim.stock != state["available"] or len(sim.borrowed) != len(loans):
        raise ValueError("生成器与独立回放的期末状态不一致")
    summary = summarize(books, users, events, loans, state)
    # 先在同盘临时目录完整写出，通过校验再替换同名文件，清单最后发布。
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp:
        out = Path(tmp)
        for name, data in (("catalog", list(books.values())), ("users", list(users.values())),
                           ("loans", loans), ("state", state), ("summary", summary)):
            (out / (name + ".json")).write_bytes(encode(data))
        with (out / "events.jsonl").open("wb") as f:
            for event in events:
                f.write(encode(event, compact=True))
        (out / "report.html").write_bytes(render(summary, batch, stage=stage).encode("utf8"))
        manifest = dict(batch_id=batch, seed=seed, timezone="Asia/Shanghai", synthetic=True,
                        stage=stage, catalog_sha256=fingerprint, sha256=hashes(out))
        (out / "manifest.json").write_bytes(encode(manifest))
        for name in (*ARTIFACTS, "manifest.json"):
            (out / name).replace(folder / name)
    return summary


@dataclass
class VerifiedBatch:
    manifest: dict
    books: dict
    users: dict
    events: list
    loans: list
    state: dict
    summary: dict


def load_verified(folder, *, expected_stage=None):
    manifest = read(folder / "manifest.json")
    stage, seed = manifest["stage"], manifest["seed"]
    if (manifest.get("synthetic") is not True or stage not in STAGE_USERS
            or expected_stage is not None and stage != expected_stage):
        raise ValueError("模拟批次标记或阶段不符")
    if hashes(folder) != manifest["sha256"]:
        raise ValueError("文件与批次清单不符，请检查输出目录")
    catalog = read(folder / "catalog.json")
    books = prepare_catalog(catalog, seed)
    users = prepare_users(books, seed, stage=stage)
    batch, fingerprint = batch_identity(books, seed, stage)
    if (batch != manifest["batch_id"] or fingerprint != manifest["catalog_sha256"]
            or catalog != list(books.values()) or read(folder / "users.json") != list(users.values())):
        raise ValueError("馆藏、读者画像或批次标识与生成参数不符")
    with (folder / "events.jsonl").open(encoding="utf8") as f:
        events = [json.loads(line) for line in f]
    loans, state = replay(books, users, events, manifest["batch_id"])
    summary = summarize(books, users, events, loans, state)
    if (loans != read(folder / "loans.json") or state != read(folder / "state.json")
            or summary != read(folder / "summary.json")):
        raise ValueError("事件回放结果与统计文件不符")
    return VerifiedBatch(manifest, books, users, events, loans, state, summary)


def verify(folder, *, expected_stage=None):
    return load_verified(folder, expected_stage=expected_stage).summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=int, choices=STAGE_USERS, default=1, help="1 为 100 人，2 为 500 人")
    parser.add_argument("--output", type=Path, help="本地批次目录，默认按阶段分开存放")
    parser.add_argument("--seed", default=20261214, type=int)
    parser.add_argument("--catalog", type=Path, help="从指定的馆藏 JSON 数组复现，跳过内存库初始化")
    parser.add_argument("--verify", action="store_true", help="只读核验现有批次")
    args = parser.parse_args()
    folder = args.output or OUTPUT_ROOT / f"stage{args.stage}"
    try:
        if args.verify:
            summary = verify(folder, expected_stage=args.stage)
        else:
            rows = read(args.catalog) if args.catalog else seed_catalog()
            summary = generate(rows, folder, args.seed, stage=args.stage)
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps({k: v for k, v in summary.items() if k not in
                      ("top_books", "periods", "groups", "activity")}, ensure_ascii=False, indent=2))
    print(folder / "report.html")


if __name__ == "__main__":
    main()

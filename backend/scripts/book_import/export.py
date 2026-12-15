"""将本地核过的书目和原图打包为 bookitem 字段的 JSON。不会连接数据库。"""

import argparse
import hashlib
import io
import json
import re
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from PIL import Image

from .preview import DEFAULT_DIR, author_key, isbn13, key

LIMITS = {"name": 50, "author": 50, "publish": 40, "isbn": 60, "price": 20,
          "intro": 3000, "pubdate": 30, "type": 30}
PICS = Path(__file__).resolve().parents[2] / "pics"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def amount(value):
    if value is None:
        return ""
    try:
        price = Decimal(str(value))
    except InvalidOperation:
        return ""
    if not price.is_finite() or price < 0:
        return ""
    return format(price, ".2f")


def make_book(row, detail, decision):
    supplied = detail.get("isbn") or ""
    if decision.get("isbn") and not decision.get("source"):
        raise ValueError(f"条目 {row['no']} 的补充 ISBN 缺少来源")
    return {
        "name": decision.get("name") or row["title"].strip(),
        "author": decision.get("author") or row["author"].strip(),
        "publish": (decision.get("publisher") or detail.get("publisher") or "").strip(),
        "isbn": isbn13(decision.get("isbn") or supplied),
        "price": amount(decision.get("price", detail.get("price"))),
        "number": 0,
        "type": row["category"],
        "intro": (decision.get("intro") or detail.get("intro") or "").strip(),
        "pubdate": (decision.get("pubdate") or detail.get("publishTime") or "").split(" ")[0],
    }


def issues(row, detail, decision, book):
    if decision.get("hold"):
        return [decision["hold"]]
    if not detail:
        return ["尚未匹配到对应版本"]
    errors = []
    if not decision.get("matched"):
        if key(detail.get("title")) != key(row["sourceTitle"]):
            errors.append("详情题名与来源不符")
        if author_key(detail.get("author")) != author_key(row["sourceAuthor"]):
            errors.append("详情作者与来源不符")
    return errors + book_errors(book)


def book_errors(book):
    """导出和初始化共用 bookitem 字段检查，禁止传入主键或用户数据。"""
    if not isinstance(book, dict) or set(book) != set(LIMITS) | {"number"}:
        return ["字段与 bookitem 导入格式不符"]
    errors = []
    if type(book["number"]) is not int or not 0 <= book["number"] <= 2147483647:
        errors.append("库存必须为非负整数且在 INT 范围内")
    for field, size in LIMITS.items():
        value = book[field]
        if not isinstance(value, str) or not value.strip():
            errors.append("缺失或无效字段 " + field)
        elif len(value) > size or "\0" in value:
            errors.append("字段超过限制或含控制字符 " + field)
        elif field == "isbn" and isbn13(value) != value:
            errors.append("需要有效的 13 位 ISBN")
        elif field == "price" and not re.fullmatch(r"[0-9]+\.[0-9]{2}", value):
            errors.append("价格须为保留两位小数的非负金额")
    if isinstance(book["pubdate"], str) and book["pubdate"]:
        try:
            value = book["pubdate"]
            if not re.fullmatch(r"[0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2})?)?", value):
                raise ValueError
            # 仅用补齐的日期校验年月，入库数据保留来源的日期精度。
            date.fromisoformat(value + {4: "-01-01", 7: "-01"}.get(len(value), ""))
        except ValueError:
            errors.append("出版日期无效")
    return errors


def cover_bytes(path):
    if not path.is_file():
        raise ValueError("缺少封面")
    data = path.read_bytes()
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format != "JPEG" or image.width < 70 or image.height < 100:
                raise ValueError("封面格式或尺寸不符")
            image.load()
    except OSError as exc:
        raise ValueError("无法解码封面") from exc
    return data


def simulated_stock(isbn, rating_count):
    """按平台评价人数估计需求，同一 ISBN 在同一档内始终分到相同册数。"""
    count = rating_count or 0
    if count >= 20000:
        low, high = 15, 24
    elif count >= 5000:
        low, high = 9, 14
    elif count >= 500:
        low, high = 5, 8
    else:
        low, high = 2, 4
    digest = hashlib.sha256(("stock-v1:" + isbn).encode("ascii")).digest()
    return low + int.from_bytes(digest[:4], "big") % (high - low + 1)


def export(folder, pics, *, install=False, simulate_stock=False):
    catalog = read(folder / "catalog.json")
    snapshot = catalog["bookitem"] + catalog["booknewitem"]
    names = {key(b["name"]) for b in snapshot}
    isbns = {isbn13(b["isbn"]) for b in snapshot} - {""}
    edits_path = folder / "editions.json"
    edits = read(edits_path) if edits_path.exists() else {}
    # 重建书目时保留已指定的初始册数，与借还后实时余量相互独立。
    previous = folder / "books.json"
    stock = {}
    if not simulate_stock and previous.exists():
        stock = {(b["isbn"], b["name"]): b["number"] for b in read(previous)}
    rows = [r for r in read(folder / "preview.json")["rows"] if r["state"] == "新增候选"]
    if len({r["no"] for r in rows}) != len(rows):
        raise ValueError("候选序号重复")
    accepted, pending, manifest = [], [], []
    image_hashes = {}
    actions = []
    if install:
        pics.mkdir(exist_ok=True, parents=True)
    for row in rows:
        num = row["no"]
        path = folder / "metadata" / f"{num}.json"
        detail = read(path) if path.exists() else {}
        decision = edits.get(str(num), {})
        if decision and decision.get("original") != row["sourceTitle"]:
            raise ValueError(f"条目 {num} 与复核记录不一致")
        book = make_book(row, detail, decision)
        book["number"] = stock.get((book["isbn"], book["name"]), 0)
        errors = issues(row, detail, decision, book)
        code, name = book["isbn"], key(book["name"])
        if code in isbns:
            errors.append("ISBN 已存在或与其他分卷共用")
        if name in names:
            errors.append("题名已存在")
        if not errors:
            try:
                data = cover_bytes(folder / "artwork" / f"{num}.img")
            except ValueError as exc:
                errors.append(str(exc))
        if not errors:
            digest = hashlib.sha256(data).hexdigest()
            dest = pics / (code + ".jpg")
            if digest in image_hashes:
                errors.append(f"封面与 {image_hashes[digest]} 完全相同，需复核")
            if dest.is_symlink() or (dest.exists() and
                    (not dest.is_file() or hashlib.sha256(dest.read_bytes()).hexdigest() != digest)):
                errors.append("目标文件存在且不一致，未覆盖")
        if errors:
            pending.append({"no": num, "reasons": errors, "book": book,
                            "raw_isbn": detail.get("isbn") or ""})
            continue
        if simulate_stock:
            book["number"] = simulated_stock(code, detail.get("newRatingCount"))
        names.add(name)
        isbns.add(code)
        image_hashes[digest] = code
        accepted.append(book)
        manifest.append({"no": num, "isbn": code, "file": dest.name, "sha256": digest,
                         "source": decision.get("source") or "微信读书书目详情",
                         "isbn_source": "纸书书目" if decision.get("isbn") or decision.get("paper") else "微信读书",
                         "price_source": decision.get("price_source") or ("纸书定价" if decision.get("paper") else "微信读书标价"),
                         "volumes": decision.get("volumes", []),
                         "edition": detail.get("title"), "translator": detail.get("translator"),
                         "rating": detail.get("newRating"), "rating_count": detail.get("newRatingCount")})
        if not dest.exists():
            actions.append((dest, num, digest))
    if install:
        for dest, num, digest in actions:
            data = cover_bytes(folder / "artwork" / f"{num}.img")
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"条目 {num} 的图片已变更，停止处理")
            with dest.open("xb") as out:
                out.write(data)
        write(folder / "books.json", accepted)
        write(folder / "books_pending.json", pending)
        write(folder / "books_manifest.json", manifest)
    return {"total": len(rows), "ready": len(accepted), "pending": len(pending),
            "initial_copies": sum(b["number"] for b in accepted),
            "new_images": len(actions),
            "reasons": dict(Counter(reason for item in pending for reason in item["reasons"]))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--pics", type=Path, default=PICS)
    parser.add_argument("--install", action="store_true", help="保存 JSON 并补齐缺少的封面")
    parser.add_argument("--simulate-stock", action="store_true", help="为通过检查的图书生成模拟初始库存")
    args = parser.parse_args()
    result = export(args.dir, args.pics, install=args.install, simulate_stock=args.simulate_stock)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

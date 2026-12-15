"""从本地书目快照生成查重预览。全程离线，无数据库写入或模型调用。"""
import argparse
import csv
import io
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
DEFAULT_DIR = HERE.parents[1] / "data" / "book_import"
CSV_COLUMNS = ("序号", "结果", "书名", "作者", "分类", "目录原分类", "判定依据", "对照书目",
               "备选纸书数量", "备选纸书信息（仅供核对）", "原题名", "原作者")


def key(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s or "").casefold())


def author_key(name):
    s = unicodedata.normalize("NFKC", name or "")
    s = re.sub(r"^(?:\[[^\]]{1,8}\]|\([^)]{1,8}\))\s*", "", s)
    s = re.sub(r"\s*\([A-Za-z. -]+\)$", "", s)
    return key(re.sub(r"(?:编著|主编|著)$", "", s))


def isbn13(value):
    code = re.sub(r"[-\s]", "", value or "").upper()
    if re.fullmatch(r"[0-9]{9}[0-9X]", code):
        if sum((10-i) * (10 if c == "X" else int(c)) for i, c in enumerate(code)) % 11:
            return ""
        code = "978" + code[:9]
        return code + str(-sum(int(c) * (1 + 2*(i % 2)) for i, c in enumerate(code)) % 10)
    if re.fullmatch(r"97[89][0-9]{10}", code):
        if sum(int(c) * (1 + 2*(i % 2)) for i, c in enumerate(code)) % 10 == 0:
            return code
    return ""


def clean_title(title):
    # 去掉文件名中的推广语，不丢失册次、版本、卷名或冒号后的副标题。
    s = re.sub(r"【[^】]{6,}】\s*$", "", title).strip()
    promo = r"[^()（）]*(?:主演|同名|原著|果麦经典|湛庐经典|推荐|微信读书联合出品|[一-鿿]{2,6}作品)[^()（）]*"
    while match := re.search(r"[（(](" + promo + r"|elib\.cc)[)）]\s*$", s):
        if re.search(r"第.+[部集册卷]|[上下]册|[上下]卷|全集|\d+新?版|修订版", match[1]):
            break
        s = s[:match.start()].strip()
    return s or title


def category(book):
    subjects = book.get("subjects") or [book.get("category", "")]
    source = subjects[0] or ""
    head, _, sub = source.partition("-")
    if head == "精品小说":
        return {"悬疑推理": "推理", "科幻小说": "科幻", "恐怖惊悚": "悬疑",
                "情感小说": "爱情"}.get(sub, "文学")
    if head == "经济理财":
        return {"理财": "理财", "管理": "管理"}.get(sub, "经济")
    if head == "计算机" and sub in ("编程设计", "数据库"):
        return "编程"
    if head == "生活百科" and sub == "旅游":
        return "旅行"
    if head == "科学技术" and sub in ("科学科普", "自然科学"):
        return "科普"
    return {"人物传记": "传记", "男生小说": "悬疑" if sub == "悬疑灵异" else "文学"}.get(head, head or "待分类")


def local_matches(catalog):
    by_title, by_isbn = defaultdict(list), defaultdict(list)
    for table, state in [("bookitem", "已有馆藏"), ("booknewitem", "已有待审")]:
        for b in catalog[table]:
            ref = (state, f"{table} #{b['bid']} · {b['name']} / {b['author']}", author_key(b["author"]))
            by_title[key(b["name"])].append(ref)
            if code := isbn13(b["isbn"]):
                by_isbn[code].append(ref)
    return by_title, by_isbn


def classify(books, catalog, decisions):
    """一本源书对应一条结果。先排除已有书，再按信息完整度选择批内保留项。"""
    existing, codes = local_matches(catalog)
    id_set = {b["id"] for b in books}
    if len(id_set) != len(books) or not all(id_set) or decisions.keys() - id_set:
        raise ValueError("书号缺失、重复，或复核清单与输入不对应")
    ordered = sorted(books, key=lambda b: (not bool(b.get("subjects")), not bool(b.get("date")), b["id"]))
    kept_titles, kept_codes, rows = {}, {}, []
    for n, b in enumerate(ordered, 1):
        edit = decisions.get(b["id"], {})
        title = edit.get("title") or clean_title(b["title"])
        author = edit.get("author") or b["author"].strip()
        isbn = isbn13(b.get("isbn"))
        title_id = key(edit.get("work") or title)
        writer = author_key(edit.get("writer") or author)
        note = edit.get("note", "")
        kind = edit.get("category") or category(b)
        row = dict(no=n, title=title, author=author, sourceTitle=b["title"], sourceAuthor=b["author"],
                   category=kind, sourceCategory=" / ".join(b.get("subjects", [])) or b.get("category", ""),
                   editions=[], ref="", note=note, state="新增候选")
        rows.append(row)
        if author == "公众号" or kind == "期刊杂志":
            row.update(state="非单行本", note="公众号或期刊，暂不纳入图书")
            continue
        same_name = existing.get(title_id, [])
        matches = codes.get(isbn) or [m for m in same_name if writer and m[2] == writer]
        prev = kept_codes.get(isbn) or kept_titles.get(title_id)
        if matches:
            state, ref, _ = matches[0]
            row.update(state=state, ref=ref, note=note or ("ISBN 相同" if isbn in codes else "同书名、同作者"))
        elif same_name:
            row.update(state="需要复核", ref=same_name[0][1], note=note or "与本地书目同名，作者不同或缺失")
        elif prev:
            duplicate = isbn in kept_codes or (writer and writer == prev[1])
            row.update(state="批内重复" if duplicate else "需要复核", ref=prev[0],
                       note=note or ("ISBN 相同" if isbn in kept_codes else
                                     "同书名、同作者" if duplicate else "同名但作者不同或缺失"))
        elif edit.get("hold") or not title_id or not writer or author in ("未知作者", "佚名") or author.endswith("译"):
            row.update(state="需要复核", note=note or "需核实题名或作者")
        elif len(title) > 50 or len(author) > 50:
            row.update(state="需要复核", note="超过现有表的 50 字限制，未截断")
        elif b.get("isbn") and not isbn:
            row.update(state="需要复核", note="ISBN 校验失败")
        else:
            ref = (f"#{n:03} · {title} / {author}", writer)
            kept_titles[title_id] = ref
            if isbn:
                kept_codes[isbn] = ref
    return rows


def match_editions(rows, archive, catalog):
    """只保留著者与题名均有依据的纸书线索，不能用旧版书号替代目标版书号。"""
    wanted = defaultdict(list)
    for row in rows:
        if row["state"] == "新增候选":
            wanted[key(row["title"])].append(row)
    editions = defaultdict(dict)
    _, catalog_codes = local_matches(catalog)
    owners = defaultdict(set)
    with ZipFile(archive) as zip_file:
        for member in zip_file.namelist():
            if not member.endswith(".csv"):
                continue
            with zip_file.open(member) as stream:
                reader = csv.reader(io.TextIOWrapper(stream, encoding="gb18030", errors="replace", newline=""))
                for values in reader:
                    if len(values) != 11 or values[2] != "1" or not values[7]:
                        continue
                    _, _, _, author, _, _, year, raw, publisher, title, price = values
                    if not publisher or not year or "\ufffd" in author + title + publisher:
                        continue
                    title_key = key(title)
                    if title_key not in wanted:
                        continue
                    code = isbn13(raw)
                    if not code or code in catalog_codes or re.search(r"全.{1,5}[册卷部]|套装|全套", price):
                        continue
                    for row in wanted[title_key]:
                        writer = author_key(row["author"])
                        if len(writer) >= 2 and writer in key(author):
                            owners[code].add(row["no"])
                            editions[row["no"]][code] = dict(isbn=code, author=author, title=title,
                                                            year=year, publisher=publisher, price=price)
    for row in rows:
        unambiguous = [e for code, e in editions[row["no"]].items() if len(owners[code]) == 1]
        row["editions"] = sorted(unambiguous, key=lambda ed: ed["year"], reverse=True)


def excel_text(s):
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s


def save_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)
        for r in rows:
            refs = " | ".join(" · ".join(e.values()) for e in r["editions"])
            fields = [r["no"], r["state"], r["title"], r["author"], r["category"], r["sourceCategory"],
                      r["note"], r["ref"], len(r["editions"]), refs, r["sourceTitle"], r["sourceAuthor"]]
            writer.writerow([excel_text(str(x)) for x in fields])


def save(directory, summary, rows):
    payload = json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False)
    (directory / "preview.json").write_text(payload, encoding="utf8")
    save_csv(directory / "preview.csv", rows)
    save_csv(directory / "candidates.csv", [r for r in rows if r["state"] == "新增候选"])
    template = (HERE / "preview.html").read_text(encoding="utf8")
    # 数据保存在应用程序不可执行的 JSON 块，防止书名提前关闭 script 标签。
    html = template.replace("__PAYLOAD__", payload.replace("<", r"\u003c"))
    (directory / "preview.html").write_text(html, encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    directory = parser.parse_args().dir

    def load(name):
        return json.loads((directory / name).read_text(encoding="utf-8-sig"))

    data, catalog = load("selection.json"), load("catalog.json")
    edits = load("decisions.json") if (directory / "decisions.json").is_file() else {}
    rows = classify(data["books"], catalog, edits)
    if len(rows) != data["counts"]["unique"]:
        raise ValueError("汇总和书目行数不一致")
    archive = directory / "wenzhou.zip"
    if archive.is_file():
        match_editions(rows, archive, catalog)
    new = [r for r in rows if r["state"] == "新增候选"]
    summary = {
        **data["counts"], "catalog": len(catalog["bookitem"]), "pending": len(catalog["booknewitem"]),
        "states": dict(Counter(r["state"] for r in rows)),
        "categories": dict(Counter(r["category"] for r in new).most_common()),
        "withEdition": sum(bool(r["editions"]) for r in new),
        "editionCount": sum(len(r["editions"]) for r in new),
        "multiEdition": sum(len(r["editions"]) > 1 for r in new),
        "existingCategories": sorted({b["type"] for b in catalog["bookitem"] if b["type"]}),
    }
    save(directory, summary, rows)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

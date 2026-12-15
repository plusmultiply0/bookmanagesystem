"""从校验通过的事件和借阅单重新汇总，报告可直接离线阅读。"""

from collections import Counter
from datetime import date, datetime
from html import escape
from math import ceil

from .inputs import ACTIVITY, DAYS, END, GROUPS, STAGE_NAMES, START


def percent(n, total):
    return round(100 * n / total, 2) if total else 0.0


def summarize(books, users, events, loans, state):
    actions = Counter(e["action"] for e in events)
    status = Counter(l["status"] for l in loans)
    checkout = Counter(l["isbn"] for l in loans)
    sessions = [e for e in events if e["action"] == "impression"]
    views = [e for e in events if e["action"] == "view"]
    viewed_sessions = {e["session_id"] for e in views}
    searches = [e for e in events if e["action"] == "search"]
    visited = {e["user_id"] for e in sessions}
    exposed = {code for e in sessions for code in e["results"]}
    periods = [Counter() for _ in range(24)]
    for event in events:
        day = date.fromisoformat(event["time"][:10])
        month = (day.year - START.year) * 12 + day.month - START.month - int(day.day < 15)
        periods[month][event["action"]] += 1

    def group_stats(field, levels):
        result = {}
        for level in levels:
            ids = {uid for uid, u in users.items() if u[field] == level}
            subset = [e for e in views if e["user_id"] in ids]
            hits = sum(books[e["isbn"]]["type"] in users[e["user_id"]]["primary"] for e in subset)
            result[level] = dict(users=len(ids), visits=sum(e["user_id"] in ids for e in sessions),
                                 views=len(subset), primary_pct=percent(hits, len(subset)),
                                 borrows=sum(l["user_id"] in ids for l in loans))
        return result

    attempts = actions["borrow"] + actions["borrow_rejected"]
    top_n = ceil(0.2 * len(books))
    return dict(
        start=START.isoformat(), end=END.isoformat(), days=DAYS, users=len(users),
        books=len(books), events=len(events), actions=actions, visits=len(sessions),
        sources=Counter(e["source"] for e in sessions),
        search_no_click=sum(e["session_id"] not in viewed_sessions for e in searches),
        search_pct=percent(len(searches), len(sessions)),
        weekend_pct=percent(sum(datetime.fromisoformat(e["time"]).weekday() >= 5
                                for e in sessions), len(sessions)),
        evening_pct=percent(sum(int(e["time"][11:13]) >= 18 for e in sessions), len(sessions)),
        cold_users=sum(u["activity"] == "冷启动" for u in users.values()),
        inactive_users=len(users) - len(visited), cold_books=sum(b["cold"] for b in books.values()),
        unexposed=len(books) - len(exposed), viewed_books=len({e["isbn"] for e in views}),
        borrowed_books=len(checkout), initial_stock=sum(b["number"] for b in books.values()),
        available=sum(state["available"].values()), loan_status=status,
        overdue_returned=sum(l["overdue"] and l["status"] == "returned" for l in loans),
        overdue_active=sum(l["overdue"] and l["status"] != "returned" for l in loans),
        rejected=Counter(e["reason"] for e in events if e["action"] == "borrow_rejected"),
        collections=len(state["collections"]), collect_pct=percent(actions["collect"], len(views)),
        attempt_pct=percent(attempts, len(views)), borrow_pct=percent(len(loans), len(views)),
        top20_pct=percent(sum(n for _, n in checkout.most_common(top_n)), len(loans)),
        top_books=[dict(isbn=c, name=books[c]["name"], borrows=n) for c, n in checkout.most_common(10)],
        groups=group_stats("group", GROUPS), activity=group_stats("activity", ACTIVITY),
        periods=[dict(start=f"{2024 + (11+i)//12}-{(11+i)%12+1:02d}-15", visits=c["impression"],
                      views=c["view"], collections=c["collect"], borrows=c["borrow"],
                      returns=c["return_approved"]) for i, c in enumerate(periods)])


def render(s, batch, *, stage=1):
    def table(headers, rows):
        head = "".join(f"<th>{x}</th>" for x in headers)
        body = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in row)
                       + "</tr>" for row in rows)
        return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'

    actions, status, months = s["actions"], s["loan_status"], s["periods"]
    total = actions.get("borrow", 0)
    breakdown = ""
    if stage == 2:
        reasons = s["rejected"]
        breakdown = (f"<p>其中库存不足 {reasons.get('out_of_stock', 0)} 次，"
                     f"逾期未还 {reasons.get('overdue', 0)} 次，达到借阅上限 {reasons.get('limit', 0)} 次。</p>")
    cards = "".join(f"<section><span>{label}</span><strong>{value:,}</strong><small>{note}</small></section>"
                    for label, value, note in [
                        ("访问会话", s["visits"], f'搜索进入占 {s["search_pct"]}%'),
                        ("详情浏览", actions.get("view", 0), f'覆盖 {s["viewed_books"]} 种书'),
                        ("收藏操作", actions.get("collect", 0), f'期末有效收藏 {s["collections"]} 条'),
                        ("成功借阅", total, f'覆盖 {s["borrowed_books"]} 种书')])
    peak = max([m["borrows"] for m in months] + [1])
    bars = "".join(f'<div title="{m["start"]} 起 · {m["borrows"]} 笔借阅">'
                   f'<b>{m["borrows"]}</b><i style="height:{120*m["borrows"]/peak:.1f}px"></i>'
                   f'<small>{m["start"][5:7]}</small></div>' for m in months)
    groups = table(["阅读偏好", "人数", "浏览", "主偏好命中", "借阅"],
                   [(k, r["users"], r["views"], f'{r["primary_pct"]}%', r["borrows"])
                    for k, r in s["groups"].items()])
    activity = table(["活跃度", "人数", "访问", "浏览", "借阅"],
                     [(k, r["users"], r["visits"], r["views"], r["borrows"])
                      for k, r in s["activity"].items()])
    ranking = table(["模拟借阅前五", "借阅笔数"], [(r["name"], r["borrows"]) for r in s["top_books"][:5]])
    details = table(["起始日", "访问", "浏览", "收藏", "借阅", "归还"],
                    [[m[k] for k in ("start", "visits", "views", "collections", "borrows", "returns")]
                     for m in months])
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>模拟读者行为 · {STAGE_NAMES[stage]}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f5f4ed;color:#163c36;font:15px/1.65 system-ui,"Microsoft YaHei",sans-serif}}
main{{max-width:1120px;margin:auto;padding:32px 20px}}header{{border-top:4px solid #166450;padding-top:18px}}
h1,h2,p{{margin:0 0 10px}}h1{{font:700 34px/1.5 Georgia,"SimSun",serif}}h2{{font-size:18px}}
span,small,footer{{color:#536962}}small{{font-size:13px}}section,article{{background:white;border:1px solid #dbe2da;border-radius:12px;padding:18px;min-width:0}}
.grid,.cards{{display:grid;grid-template-columns:repeat(2,1fr);gap:14px;margin:16px 0}}
.cards{{grid-template-columns:repeat(4,1fr)}}strong{{display:block;color:#14614f;font-size:30px}}
.scroll{{overflow:auto}}.bars{{display:flex;min-width:695px;gap:6px;align-items:end;text-align:center;margin:14px 0 6px}}
.bars div{{flex:1;font-size:12px}}i{{display:block;background:#27856e;border-radius:4px 4px 0 0;margin:3px auto}}
.bars div:nth-child(n+13) i{{background:#d49846}}table{{border-collapse:collapse;width:100%;font-size:14px}}
th,td{{text-align:right;border-bottom:1px solid #e5ebe5;white-space:nowrap;padding:7px 5px}}
th:first-child,td:first-child{{text-align:left;white-space:normal}}th{{color:#52675f;font-weight:500}}
summary{{cursor:pointer;font-weight:bold}}footer{{margin-top:15px;font-size:13px;overflow-wrap:anywhere}}
@media(max-width:800px){{.grid{{grid-template-columns:1fr}}.cards{{grid-template-columns:1fr 1fr}}main{{padding:16px 10px}}h1{{font-size:26px}}}}
</style><main><header><span>{STAGE_NAMES[stage]}　/　离线模拟　·　{s['start']} 至 {s['end']}</span>
<h1>{s['users']} 名虚拟读者的两年借阅记录</h1>
<p>模拟馆藏共 {s['books']} 种书。预留 {s['cold_users']} 名无历史读者及 {s['cold_books']} 种未曝光图书用于冷启动评估。</p></header>
<div class="cards">{cards}</div>
<article><h2>每月成功借阅笔数</h2><div class="scroll"><div class="bars">{bars}</div></div>
<small>横轴为起始月份，每期从当月 15 日到次月 14 日。绿色为第一年，赭色为第二年。</small>
<details><summary>查看每期明细</summary>{details}</details></article>
<div class="grid"><article><h2>阅读偏好</h2>{groups}<small>命中率为该组浏览中属于主偏好分类的比例，包含回访和榜单流量。</small></article>
<article><h2>活跃度与转化</h2>{activity}<p>每百次浏览产生 {s['collect_pct']} 次收藏、{s['attempt_pct']} 次借阅尝试，成功借阅 {s['borrow_pct']} 次。</p>
<p>晚间访问占 {s['evening_pct']}%，周末访问占 {s['weekend_pct']}%。</p></article>
<article><h2>借阅分布</h2>{ranking}<p>借阅最多的前 20% 书目贡献了 {s['top20_pct']}% 的成功借阅。</p></article>
<article><h2>库存与借还核对</h2><p>共 {total} 笔借阅，其中已还 {status.get('returned', 0)} 笔、在借 {status.get('open', 0)} 笔、待审批 {status.get('pending', 0)} 笔。待审批期间仍占用库存。</p>
<p>逾期归还 {s['overdue_returned']} 笔，期末逾期未还 {s['overdue_active']} 笔。拒借共 {actions.get('borrow_rejected', 0)} 次。</p>{breakdown}
<p>起始 {s['initial_stock']:,} 册，期末模拟可借 {s['available']:,} 册。已逐条回放 {s['events']:,} 条事件，校验时间、曝光、借还及逐书库存。</p>
<small>全部用户和行为均为模拟数据，未修改业务数据库。</small></article></div>
<footer>批次 {escape(batch)}　·　上海时间　·　模拟结果不代表真实读者偏好</footer></main></html>
"""

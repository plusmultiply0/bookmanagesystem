"""独立重放事件，校验时序与业务约束并推导期末状态。"""

from collections import Counter
from datetime import datetime, timedelta

from .inputs import CUTOFF, START, ZONE, due_date, overdue


def replay(books, users, events, batch):
    stock = {code: b["number"] for code, b in books.items()}
    active = {uid: {} for uid in users}
    saved, borrowed, viewed = set(), set(), set()
    loans, orders, pages = {}, {}, {}
    previous = datetime(START.year, START.month, START.day, tzinfo=ZONE)
    for i, event in enumerate(events, 1):
        def check(ok, message):
            if not ok:
                raise ValueError(f"事件 {i} {message}")

        def visible(code):
            check(code in books, "书号不存在")
            b = books[code]
            check(not b["cold"] and b["published_on"] <= b["available_on"] <= day,
                  "冷启动书目被使用或图书尚未出版、入馆")

        uid, sid = event["user_id"], event["session_id"]
        action, source = event["action"], event["source"]
        when = datetime.fromisoformat(event["time"])
        day = when.date().isoformat()
        check(event["batch_id"] == batch and event["event_id"] == i, "批次或序号不符")
        check(when.tzinfo == ZONE and previous <= when < CUTOFF, "时间越界或逆序")
        check(int(when.timestamp()) * 1000 == event["timestamp_ms"], "时间戳不一致")
        previous = when
        check(uid in users and users[uid]["activity"] != "冷启动", "用户无效")
        check(users[uid]["registered_on"] <= day, "早于注册日期")

        if action in ("search", "impression"):
            codes = event["results"]
            check(codes and len(set(codes)) == len(codes), "结果为空或重复")
            for code in codes:
                visible(code)
            if action == "search":
                field, query = event["field"], event["query"]
                check(source == "search" and sid not in orders and sid not in pages, "搜索会话重复")
                check(query and field in ("name", "author", "type", "publish"), "检索条件不合法")
                check(all(query in books[c][field] for c in codes), "结果与关键词不匹配")
                orders[sid] = (uid, set(codes))
            else:
                check(sid not in pages, "曝光会话重复")
                if source == "search":
                    check(sid in orders and orders[sid][0] == uid and
                          set(codes) <= orders[sid][1], "曝光不属于搜索结果")
                if source == "favorites":
                    check(all((uid, c) in saved for c in codes), "收藏页包含未收藏图书")
                pages[sid] = (uid, source, set(codes))
            continue

        code = event["isbn"]
        visible(code)
        pair, click = (uid, code), (sid, code)
        if action in ("return_request", "return_approved"):
            loan = loans.get(event["loan_id"])
            check(loan and loan["user_id"] == uid and loan["isbn"] == code and
                  code in active[uid], "归还未匹配在借记录")
            if action == "return_request":
                check(loan["status"] == "open", "不能重复提交归还")
                loan.update(status="pending", requested_at=event["time"])
            else:
                check(loan["status"] == "pending", "未申请即审批")
                started = active[uid].pop(code)
                stock[code] += 1
                check(stock[code] == event["remaining"] <= books[code]["number"], "归还后库存不符")
                loan.update(status="returned", returned_at=event["time"],
                            overdue=overdue(started, when))
            continue

        check(sid in pages and pages[sid][:2] == (uid, source) and code in pages[sid][2],
              "行为没有对应的曝光")
        if action == "view":
            check(click not in viewed, "同一会话重复浏览")
            viewed.add(click)
            continue
        check(click in viewed, "未浏览即操作")
        if action == "collect":
            check(pair not in saved, "重复收藏")
            saved.add(pair)
        elif action == "uncollect":
            check(pair in saved, "取消不存在的收藏")
            saved.remove(pair)
        elif action in ("borrow", "borrow_rejected"):
            check(pair not in borrowed, "同一读者重复借阅同书")
            blocked = {"out_of_stock": stock[code] <= 0, "limit": len(active[uid]) >= 5,
                       "overdue": any(overdue(t, when) for t in active[uid].values())}
            if action == "borrow_rejected":
                check(blocked.get(event["reason"]), "拒借原因不成立")
                continue
            check(not any(blocked.values()), "违规借出")
            check(event["due"] == due_date(when.date()).isoformat(), "应还日期不符")
            lid = event["loan_id"]
            check(lid not in loans, "借阅单号重复")
            borrowed.add(pair)
            active[uid][code] = when
            stock[code] -= 1
            check(stock[code] == event["remaining"] >= 0, "借阅后库存不符")
            loans[lid] = dict(loan_id=lid, user_id=uid, isbn=code, borrowed_at=event["time"],
                              due=event["due"], status="open", requested_at=None, returned_at=None)
        else:
            raise ValueError(f"未知动作 {action}")

    if not orders.keys() <= pages.keys():
        raise ValueError("搜索缺少曝光记录")
    outstanding = Counter()
    for loan in loans.values():
        if loan["status"] != "returned":
            loan["overdue"] = overdue(datetime.fromisoformat(loan["borrowed_at"]),
                                      CUTOFF - timedelta(seconds=1))
            outstanding[loan["isbn"]] += 1
    if any(stock[c] + outstanding[c] != b["number"] for c, b in books.items()):
        raise ValueError("期末逐书库存不守恒")
    return list(loans.values()), dict(available=stock, collections=[
        dict(user_id=uid, isbn=code) for uid, code in sorted(saved)])

"""馆务操作审计。只返回业务白名单字段，不保存失败请求的原始参数。"""
from datetime import datetime, timedelta
import json
import re

from flask import current_app, request
from sqlalchemy.exc import SQLAlchemyError

from libraryms import app, db
from libraryms.catalog_actions import AdminOperationLog as Log, CatalogError
from libraryms.operations import api, audit, paginate

GROUPS = {
    "馆藏": {"submit": "提交新书", "edit": "编辑图书", "delete": "删除图书"},
    "批量导入导出": {"batch_import": "批量导入", "book_export": "导出馆藏", "overdue_export": "导出到期清单"},
    "库存": {"stock_policy": "设置预警线", "stock_adjust": "调整库存"},
    "读者": {"reader_edit": "编辑读者", "reader_delete": "删除读者"},
    "审核": {"approve": "通过新书", "reject": "驳回新书", "review": "审核新书",
           "return_approve": "通过归还", "return_reject": "驳回归还"},
    "催还": {"remind": "发送催还通知"},
    "检索索引": {"index_check": "检查索引", "index_sync": "增量同步", "index_rebuild": "全量重建",
               "index_start": "发起索引任务"},
}
ACTIONS = {k: (group, label) for group, items in GROUPS.items() for k, label in items.items()}
WRITES = {
    "toaddnewbook": "submit", "toeditbook": "edit", "delbook": "delete", "newbookaction": "review",
    "stock_policy": "stock_policy", "stock_adjust": "stock_adjust", "import_confirm": "batch_import",
    "toeditusr": "reader_edit", "todelusr": "reader_delete", "toreturn": "return_approve",
    "denyreturn": "return_reject", "send_reminders": "remind", "admin_index_start": "index_start",
}
FIELDS = {"name": "书名", "isbn": "ISBN", "author": "作者", "publish": "出版社", "pubdate": "出版日期",
          "type": "分类", "intro": "简介", "price": "定价", "number": "可借库存", "threshold": "预警线",
          "account": "账号状态", "sex": "性别", "tel": "电话", "status": "审核状态", "pending": "待审册数"}
BEIJING = timedelta(hours=8)


def record_failure(status):
    """失败日志单独提交，先回滚失败的业务事务。审计库不可用时保留原响应。"""
    if request.args.get("source", "live") != "live":
        return
    action = WRITES.get(request.endpoint)
    if request.method == "GET" and "export" in request.args:
        action = {"admin_catalog": "book_export", "admin_overdue": "overdue_export"}.get(request.endpoint)
    if not action or request.method == "OPTIONS":
        return
    if request.is_json and status != 413:
        data = request.get_json(silent=True)
        if isinstance(data, dict):
            if data.get("source", "live") != "live":
                return
            if action == "index_start" and data.get("mode") in ("check", "sync", "rebuild"):
                action = "index_" + data["mode"]
    reason = {400: "参数校验未通过", 403: "没有操作权限", 404: "目标不存在", 409: "状态冲突或已处理",
              413: "文件过大", 503: "依赖服务暂不可用"}.get(status, "请求未完成")
    try:
        db.session.rollback()
        audit(action, result="failed", reason=reason, http=status)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.warning("未能写入管理员失败记录，请检查馆务日志表")


def reader_changes(uid, profile, data):
    before, after = {}, {}
    for field in ("sex", "tel", "intro"):
        old, new = getattr(profile, field) or "", data[field].strip()
        if old != new:
            before[field] = "已填写" if old else "未填写"
            after[field] = "已修改" if new else "已清空"
    audit("reader_edit", reader_id=uid, before=before, after=after)


def display(value):
    text = str(value if value is not None else "")
    text = re.sub(r"(?<!\d)(1\d{2})\d{4}(\d{4})(?!\d)", r"\1****\2", text)
    return re.sub(r"[\w.+-]+@[\w.-]+", "•••@•••", text)


def entry(row, detail=False):
    try:
        data = json.loads(row.changes)
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    group, label = ACTIONS.get(row.action, ("其他", "其他操作"))
    before, after = data.get("before") or {}, data.get("after") or {}
    if not isinstance(before, dict) or not isinstance(after, dict):
        before, after = {}, {}
    bid = row.book_id or data.get("book_id")
    title = after.get("name") or before.get("name") or data.get("name")
    if row.action == "stock_adjust":
        before, after = {"number": data.get("previous")}, {"number": data.get("current")}
    if row.action == "stock_policy":
        before, after = {"threshold": data.get("previous")}, {"threshold": data.get("threshold")}
    target = " / ".join(filter(None, [
        display(title), f"馆藏 #{bid}" if bid else "", f"待审 #{row.pending_id}" if row.pending_id else "",
        *(f"{text} #{data[k]}" for k, text in (("reader_id", "读者"), ("batch_id", "批次"),
          ("task_id", "任务"), ("return_id", "归还")) if type(data.get(k)) is int)
    ]))
    if not target:
        target = display(data.get("scope")) or group
    if row.action == "remind" and "loans" in data:
        data["count"] = len(data["loans"])
    labels = {"imported": "入馆", "skipped": "跳过", "failed": "失败", "covers": "封面", "count": "条数",
              "copies": "册数", "duration_ms": "耗时（毫秒）", "http": "HTTP"}
    notes = [f"{text} {data[k]}" for k, text in labels.items() if type(data.get(k)) is int]
    if data.get("cover"):
        notes.append("包含封面")
    if data.get("reason"):
        notes.insert(0, display(data["reason"]))
    item = dict(id=row.id, operator=display(row.admin_name), group=group, action=label, target=target,
                result=row.result, time=(row.created_at+BEIJING).isoformat(), summary=" · ".join(notes))
    if detail:
        changes = []
        for k, text in FIELDS.items():
            a, b = before.get(k), after.get(k)
            if a == b or (a in ("", None) and b in ("", None)):
                continue
            if group == "读者":
                a = "已填写" if a and a != "未填写" else "未填写"
                b = "已修改" if b and b != "已清空" else "已清空"
                if k == "account":
                    a, b = "在册", "已删除"
            changes.append(dict(field=text, before=display(a), after=display(b)))
        item.update(isbn=display(row.isbn), changes=changes)
    return item


@app.get("/api/admin/operation-logs")
@api
def admin_logs():
    args = request.args
    if "id" in args:
        row = Log.query.filter_by(id=args.get("id", type=int)).first()
        if not row:
            raise CatalogError("操作记录不存在", 404)
        return entry(row, detail=True)
    query = Log.query
    group, result = args.get("group"), args.get("result")
    if group:
        if group not in GROUPS:
            raise CatalogError("未知业务类型")
        query = query.filter(Log.action.in_(list(GROUPS[group])))
    if result:
        if result not in ("success", "failed"):
            raise CatalogError("未知操作结果")
        query = query.filter_by(result=result)
    term = args.get("operator", "").strip()
    if term:
        query = query.filter(Log.admin_name.contains(term, autoescape=True))
    try:
        start = datetime.strptime(args["start"], "%Y-%m-%d")-BEIJING if args.get("start") else None
        end = datetime.strptime(args["end"], "%Y-%m-%d")+timedelta(days=1)-BEIJING if args.get("end") else None
    except (ValueError, OverflowError) as exc:
        raise CatalogError("日期格式无效") from exc
    if start and end and start >= end:
        raise CatalogError("起始日期不能晚于结束日期")
    if start:
        query = query.filter(Log.created_at >= start)
    if end:
        query = query.filter(Log.created_at < end)
    page = paginate(query.order_by(Log.created_at.desc(), Log.id.desc()), query.count())
    page["items"] = [entry(row) for row in page["items"]]
    return dict(page, groups=list(GROUPS))

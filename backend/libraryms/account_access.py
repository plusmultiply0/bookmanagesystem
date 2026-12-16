"""只在正式应用上校验登录，独立的只读演示应用不挂载这些钩子。"""
from flask import g, jsonify, request
from flask_jwt_extended import get_jwt, verify_jwt_in_request
from flask_jwt_extended.exceptions import JWTExtendedException
from jwt import PyJWTError

from libraryms import app, db
from libraryms.account_security import AccountSecurity
from libraryms.models import adminusr, normalusr

PROFILE = {"self", "selfavatar", "selfchange", "pwdchange", "selfidea", "addidea", "delidea", "delideas",
           "userprofile", "userprofilealldata", "userrecommend", "my_notifications", "read_notifications"}
READER = {"collectdata", "tocollect", "borrowdata", "toborrow", "beforetoreturn",
          "defaultdata", "defaultpay"}
MANAGEMENT = {"usrdata", "usrsexdata", "usrcollectdata", "usrcollectanalysisdata",
              "usrborrowdata", "usrborrowanalysisdata", "usrborrowlistdata",
              "admin_data", "admin_catalog", "newbookdata", "newbookaction", "delbook", "toeditbook", "toaddnewbook",
              "toeditusr", "todelusr", "toreturn", "denyreturn",
              "import_preview", "import_confirm", "import_history", "admin_stock", "stock_adjust",
              "stock_policy", "stock_changes", "admin_overdue", "send_reminders", "reminder_history",
              "admin_logs", "admin_index_status", "admin_index_tasks", "admin_index_start"}
BOARD = {"messagebcdata", "addmbcomment", "mbcommentlike", "mbuploadimages"}
BOARD_ADMIN = {"settopmbcomment", "deletembcomment", "delete_image"}
PRIVATE = PROFILE | READER | MANAGEMENT | BOARD | BOARD_ADMIN


def session_account(claims, lock=False):
    role, uid = claims.get("account_role"), claims.get("account_id")
    if role not in ("reader", "admin") or type(uid) is not int or uid <= 0 or not claims.get("exp"):
        return None
    state = db.session.get(AccountSecurity, (role, uid), with_for_update=lock)
    if not state or state.version != claims.get("account_version"):
        return None
    account = db.session.get(adminusr if role == "admin" else normalusr, uid)
    if not account or account.username != claims.get("sub"):
        return None
    return account, state


@app.before_request
def authorize_account():
    endpoint = request.endpoint
    if request.method == "OPTIONS" or endpoint not in PRIVATE:
        return
    try:
        verify_jwt_in_request()
        pair = session_account(get_jwt(), lock=endpoint == "pwdchange")
    except (JWTExtendedException, PyJWTError):
        pair = None
    if not pair:
        return jsonify(msg="登录已失效，请重新登录"), 401
    g.account, g.security = pair
    if endpoint in MANAGEMENT or endpoint in BOARD_ADMIN:
        if g.security.role != "admin":
            return jsonify(msg="需要管理员权限"), 403
        return

    if endpoint == "mbuploadimages":
        # 上传请求是 multipart，不解析为普通 JSON 表单。
        return
    if endpoint == "selfavatar" and not request.is_json:
        # 文件大小先由头像处理器检查，再解析 multipart。
        data = {}
    else:
        data = request.args if request.method in ("GET", "HEAD") else request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(msg="请求格式错误"), 400
    if endpoint == "addmbcomment":
        if data.get("fromId") != g.account.username:
            return jsonify(msg="账号不匹配"), 403
        if data.get("type") == "parent" and (data.get("settop") != 0 or data.get("likeNum") != 0):
            return jsonify(msg="新留言不能预设置顶或点赞数"), 400
    # 兼容旧版借阅和收藏表单，但只允许使用令牌所属的账号。
    key = "borrowusr" if endpoint in {"toborrow", "beforetoreturn"} else "username"
    if (endpoint in READER or key in data) and data.get(key) != g.account.username:
        return jsonify(msg="账号不匹配"), 403
    if endpoint != "pwdchange":
        # 历史业务表只有用户名，同名账号不能共享资料。
        other = normalusr if g.security.role == "admin" else adminusr
        if other.query.filter_by(username=g.account.username).first():
            return jsonify(msg="存在同名账号，请联系管理员核对资料"), 409


@app.after_request
def private_response(response):
    if request.endpoint in PRIVATE:
        response.headers["Cache-Control"] = "no-store"
        if response.status_code >= 400 and response.status_code != 401 and getattr(g, "account", None) is not None and isinstance(g.account, adminusr):
            from libraryms.admin_logs import record_failure
            record_failure(response.status_code)
    return response

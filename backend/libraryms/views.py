from libraryms import app
from flask_cors import cross_origin
from flask import g, jsonify, make_response, render_template, request, send_file
import os

from flask_jwt_extended import create_access_token

from libraryms import db
from libraryms.account_security import authenticate, hash_password
from libraryms import account_access
from libraryms.avatar import avatar_url
from libraryms.collection_actions import change_collections
from libraryms.collection_date import CollectionDate
from libraryms.models import normalusr,adminusr,usrinfo,usridea,bookitem,bookCollect,bookBorrow,bookBorrowHistory,booknewitem,bookDefaultRecord,messageboardparentcomment,messageboardchildcomment

import random
import re
import secrets
from werkzeug.security import check_password_hash
from functools import wraps

from services.login_guard import CHALLENGE_TTL, LoginLimited, Misaligned, login_guard
from services.puzzle_image import draw_puzzle
from services.redis_backend import RedisUnavailable


def _frontend_page(status=200):
    response = make_response(render_template('index.html'), status)
    response.cache_control.no_cache = True
    return response


@app.route('/')
@app.route('/login')
@app.route('/register')
@app.route('/bookpreview')
@app.route('/preview/books')
@app.route('/preview/hotRanking')
@app.route('/permissionerror')
@app.route('/home')
@app.route('/home/bookList')
@app.route('/home/hotRanking')
@app.route('/home/messageBoard')
@app.route('/home/borrowList')
@app.route('/home/borrowHistory')
@app.route('/home/defaultRecord')
@app.route('/home/collectList')
@app.route('/home/self')
@app.route('/home/userProfile')
@app.route('/home/infoCheck')
@app.route('/home/readerManage')
@cross_origin()
def index():
    return _frontend_page()

@app.errorhandler(404)
def indexerror(error):
    return _frontend_page(404)

@app.route('/images/<filename>')
def get_image(filename):
    # 获取当前文件所在的目录
    current_dir = os.path.dirname(os.path.abspath(__file__))
    # 拼接图片文件路径
    file_path = os.path.join(current_dir, '..','pics', filename)
    # 使用 Flask 的 send_file 函数来返回图片
    return send_file(file_path, mimetype='image/jpeg')



# 登录、注册------------------------------------------------
def _login_endpoint(handler):
    @wraps(handler)
    def guarded():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(msg="请求格式错误"), 400
        username, admin = data.get("username"), data.get("isAdmin", False)
        if (not isinstance(username, str) or not username.strip() or len(username) > 128
                or not isinstance(admin, bool)):
            return jsonify(msg="请检查用户名和登录身份"), 400
        try:
            guard = login_guard()
            subject = (username, admin)
            guard.check(request.remote_addr, handler.__name__, subject)
            result = handler(data, subject, guard)
        except LoginLimited as exc:
            result = (jsonify(msg="请稍后重试", kind=exc.kind, retryAfter=exc.wait),
                      429, {"Retry-After": str(exc.wait)})
        except RedisUnavailable:
            result = jsonify(msg="验证服务暂时不可用"), 503
        response = app.make_response(result)
        response.headers["Cache-Control"] = "no-store"
        return response
    return guarded


@app.route("/login/captcha", methods=["POST"])
@cross_origin()
@_login_endpoint
def login_captcha(data, subject, guard):
    x, puzzle = draw_puzzle(data.get("previous"))
    return jsonify(**puzzle, challengeId=guard.issue(subject, x), expiresIn=CHALLENGE_TTL)


@app.route("/login/captcha/verify", methods=["POST"])
@cross_origin()
@_login_endpoint
def verify_captcha(data, subject, guard):
    challenge, x = data.get("challengeId"), data.get("x")
    if not isinstance(challenge, str) or len(challenge) != 43 or type(x) is not int:
        return jsonify(msg="拼图参数错误"), 400
    try:
        ticket = guard.verify(subject, challenge, x)
    except Misaligned:
        return jsonify(msg="拼图未对齐"), 422
    if ticket is None:
        return jsonify(msg="拼图已失效"), 410
    return jsonify(captchaToken=ticket)


@app.route("/login", methods=["POST"])
@cross_origin()
@_login_endpoint
def login(data, subject, guard):
    username, isadmin = subject
    if not guard.consume(subject, data.get("captchaToken")):
        return jsonify(msg="请重新完成安全验证"), 403
    model = adminusr if isadmin else normalusr
    account = model.query.filter_by(username=username).with_for_update().first()
    state = authenticate(account, data.get("password"))
    if not state:
        remaining = guard.failed(request.remote_addr, subject)
        return jsonify(msg="用户名、密码或登录身份错误", remaining=remaining), 401
    guard.succeeded(request.remote_addr, subject)
    return jsonify(access_token=issue_token(account, state), username=account.username)


def issue_token(account, state):
    return create_access_token(identity=account.username, additional_claims={
        "account_role": state.role, "account_id": state.account_id,
        "account_version": state.version,
    })


@app.route("/register", methods=["POST"])
@cross_origin()
def register():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(msg="请求格式错误"), 400
    fields = [data.get(key) for key in ("nickname", "password", "gender", "phone")]
    if not all(isinstance(value, str) and value.strip() and len(value) <= 30 for value in fields):
        return jsonify(msg="请检查注册信息"), 400
    username, password, gender, phone = fields
    username = username.strip()
    if any(model.query.filter_by(username=username).first() for model in (normalusr, adminusr, usrinfo)):
        return jsonify({"msg": "用户名重复！"}), 401
    db.session.add_all([normalusr(username=username, password=password),
                        usrinfo(username=username, tel=phone.strip(), sex=gender)])
    db.session.commit()
    return jsonify(msg="注册成功！", ok="true")
# --------------------------------------------------

# 个人信息页路由------------------------------------------------
@app.route('/selfdata', methods=["GET"])
@cross_origin()
def self():
    info = usrinfo.query.filter_by(username=g.account.username).first()
    if not info:
        return jsonify(msg="没有找到个人资料"), 404
    return jsonify(username=info.username, tel=info.tel, sex=info.sex, intro=info.intro,
                   avatar=avatar_url(g.security.avatar))


@app.route('/selfchange', methods=["POST"])
@cross_origin()
def selfchange():
    data = request.get_json()
    tel, intro = data.get("tel"), data.get("intro")
    if (not isinstance(tel, str) or len(tel) > 30 or not re.fullmatch(r"\+?\d[\d ()-]*\d", tel)
            or not isinstance(intro, str) or len(intro) > 120):
        return jsonify(msg="请检查电话和简介"), 400
    info = usrinfo.query.filter_by(username=g.account.username).first()
    if not info:
        return jsonify(msg="没有找到个人资料"), 404
    info.intro, info.tel = intro.strip(), tel
    db.session.commit()
    return jsonify(username=info.username, tel=info.tel, sex=info.sex, intro=info.intro)


@app.route('/pwdchange', methods=["POST"])
@cross_origin()
def pwdchange():
    data = request.get_json()
    current, password = data.get("currentPassword"), data.get("password")
    if not isinstance(current, str) or not current or len(current) > 128:
        return jsonify(msg="请输入原密码"), 400
    if not isinstance(password, str) or not password.strip() or len(password) > 30 or password == current:
        return jsonify(msg="请设置与原密码不同的新密码，最多 30 个字符"), 400
    subject = (g.account.username, g.security.role == "admin")
    try:
        guard = login_guard()
        guard.check(request.remote_addr, "pwdchange", subject)
        if not check_password_hash(g.security.password_hash, current):
            guard.failed(request.remote_addr, subject)
            return jsonify(msg="原密码不正确"), 403
        guard.succeeded(request.remote_addr, subject)
    except LoginLimited as exc:
        return jsonify(msg="尝试次数过多，请稍后再试", retryAfter=exc.wait), 429
    except RedisUnavailable:
        return jsonify(msg="验证服务暂时不可用"), 503
    g.security.password_hash = hash_password(password)
    g.security.version = secrets.token_hex(16)
    token = issue_token(g.account, g.security)
    db.session.commit()
    return jsonify(msg="ok！", access_token=token)


@app.route('/selfidea', methods=["GET"])
@cross_origin()
def selfidea():
    rows = usridea.query.filter_by(username=g.account.username).order_by(usridea.id).all()
    return [{"id": row.id, "text": row.text, "username": row.username} for row in rows]


@app.route('/addidea', methods=["POST"])
@cross_origin()
def addidea():
    text = request.get_json().get("text")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 100:
        return jsonify(msg="座右铭需填写 1 到 100 个字符"), 400
    item = usridea(username=g.account.username, text=text.strip())
    db.session.add(item)
    db.session.commit()
    return jsonify(msg="ok！", id=item.id)


@app.route('/delidea', methods=["POST"])
@cross_origin()
def delidea():
    idea_id = request.get_json().get("id")
    if type(idea_id) is not int or idea_id <= 0:
        return jsonify(msg="请指定座右铭"), 400
    deleted = usridea.query.filter_by(id=idea_id, username=g.account.username).delete()
    if not deleted:
        return jsonify(msg="没有找到这条座右铭"), 404
    db.session.commit()
    return jsonify(msg="ok！")


@app.route('/delideas', methods=["POST"])
@cross_origin()
def delideas():
    usridea.query.filter_by(username=g.account.username).delete()
    db.session.commit()
    return jsonify(msg="ok！")


# 用户画像
@app.route('/userprofile', methods=["GET"])
@cross_origin()
def userprofile():
    sth = request.args
    username = sth['username']
    tagarray = []
    bookarray = []
    # 统计借阅历史
    res1 = bookBorrowHistory.query.filter(bookBorrowHistory.borrowusr == username).all()
    for x in res1:
        bookarray.append(x.name)
    # 统计收藏信息
    res2 = bookCollect.query.filter(bookCollect.username == username).all()
    for x in res2:
        res3 = bookitem.query.filter(bookitem.isbn == x.isbn).first()
        bookarray.append(res3.name)
    # 统计所有标签
    for x in bookarray:
        res4 = bookitem.query.filter(bookitem.name == x).first()
        tagarray.append(res4.type)
    # print(bookarray)
    # print(tagarray)
    # 计算出数量最多的3个标签
    dict = {}
    tag = []
    for x in tagarray:
        dict[x] = dict.get(x,0)+1
    # print(dict)
    if len(dict)>3:
        while (len(tag)<3):
            tag.append(max(dict,key=dict.get))
            dict.pop(max(dict,key=dict.get))
    else:
        for key in dict:
            tag.append(key)
    # print(tag)
    return tag

@app.route('/userrecommend', methods=["POST"])
@cross_origin()
def userrecommend():
    sth = request.json
    tagarray = sth['tagarray']
    book = []
    # print(tagarray)
    for x in tagarray:
        res1 = bookitem.query.filter(bookitem.type == x).all()
        a = random.choice(res1)
        item = {"key": a.bid, "name": a.name, "author": a.author, "publish": a.publish, "isbn": a.isbn,"price": a.price, "number": a.number, "type": a.type, "intro": a.intro, "pubdate": a.pubdate}
        book.append(item)
    # print(book)
    return book

@app.route('/userprofilealldata', methods=["GET"])
@cross_origin()
def userprofilealldata():
    sth = request.args
    username = sth['username']
    tagarray = []
    bookarray = []
    # 统计借阅历史
    res1 = bookBorrowHistory.query.filter(bookBorrowHistory.borrowusr == username).all()
    for x in res1:
        bookarray.append(x.name)
    # 统计收藏信息
    res2 = bookCollect.query.filter(bookCollect.username == username).all()
    for x in res2:
        res3 = bookitem.query.filter(bookitem.isbn == x.isbn).first()
        bookarray.append(res3.name)
    # 统计所有标签
    for x in bookarray:
        res4 = bookitem.query.filter(bookitem.name == x).first()
        tagarray.append(res4.type)

    dict1 = {}
    result = []
    for x in tagarray:
        dict1[x] = dict1.get(x, 0) + 1

    # 取值唯一的数组
    uniquetagarray = list(set(tagarray))
    # 拆分字典，每个取值为一个字典并保存在数组中
    for x in uniquetagarray:
        subdict = dict([(key,dict1[key]) for key in [x]])
        # print(list(subdict.keys()))
        fridict = dict(type=list(subdict.keys())[0],value=list(subdict.values())[0])
        result.append(fridict)
    # print(result)
    return result

# ------------------------------------------------

# 图书类路由-----------------------------------------
@app.route('/bookdata', methods=["GET"])
@cross_origin()
def bookdata():
    res1 = bookitem.query.all()
    response = []
    for x in res1:
        item = {"key":x.bid,"name":x.name, "author":x.author, "publish":x.publish, "isbn":x.isbn, "price":x.price, "number":x.number, "type":x.type,"intro":x.intro, "pubdate":x.pubdate}
        response.append(item)
    return response

@app.route('/tocollect', methods=["POST"])
@cross_origin()
def tocollect():
    return change_collections(g.account, request.get_json())

@app.route('/collectdata', methods=["GET"])
@cross_origin()
def collectdata():
    sth = request.args
    # print(sth)
    username = sth['username']
    rows = (db.session.query(bookCollect, CollectionDate.saved_on)
            .outerjoin(CollectionDate, CollectionDate.collection_id == bookCollect.id)
            .filter(bookCollect.username == username).all())
    books = {book.isbn: book for book in bookitem.query.filter(
        bookitem.isbn.in_([row.isbn for row, _ in rows])).all()} if rows else {}
    response = []
    for x, saved_on in rows:
        res2 = books.get(x.isbn)
        if not res2:
            continue
        item = {"savedOn": saved_on.isoformat() if saved_on else None,
                "id":res2.bid,"key": res2.bid, "name": res2.name, "author": res2.author, "publish": res2.publish, "isbn": res2.isbn,
                "price": res2.price, "number": res2.number, "type":res2.type,"intro": res2.intro, "pubdate": res2.pubdate}
        response.append(item)
    return response

@app.route('/toborrow', methods=["POST"])
@cross_origin()
def toborrow():
    sth = request.json
    # print('json msg:', sth)
    borrowusr = sth['borrowusr']
    name = sth['name']
    borrownum = sth['borrownum']
    borrowdate = sth['borrowdate']
    shouldreturndate = sth['shouldreturndate']
    timestamp = sth['timestamp']

    # 余量检查和扣减在同一条语句内完成，与借阅记录一起提交。
    book = bookitem.query.filter_by(name=name).first()
    if book is None:
        return jsonify({"msg": "book not found"}), 404
    changed = bookitem.query.filter(bookitem.bid == book.bid, bookitem.number > 0).update(
        {bookitem.number: bookitem.number - 1}, synchronize_session=False)
    if not changed:
        db.session.rollback()
        return jsonify({"msg": "out of stock", "number": 0}), 409
    db.session.refresh(book)
    remaining = book.number

    hasborrow = False
    borrowitem = ''
    res1 = bookBorrow.query.filter(bookBorrow.borrowusr == borrowusr).all()
    for x in res1:
        if x.name == name:
            hasborrow = True
            borrowitem = x

    # db里查询到借阅过相关书
    if hasborrow:
        # print(borrowitem.name)
        borrowitem.borrownum = borrowitem.borrownum+1
        # 违约记录中数量+1
        res3 = bookDefaultRecord.query.filter(bookDefaultRecord.name == name).all()
        for x in res3:
            if x.borrowusr == borrowusr:
                item = x
        item.number = item.number+1
        db.session.commit()
        return jsonify({"msg": "add book num ok！", "number": remaining})
    # 第一次借书
    else:
        newborrow = bookBorrow(borrowusr=borrowusr,name=name,borrownum=borrownum,borrowdate=borrowdate,shouldreturndate=shouldreturndate,ischecking=0,returnnum=0)
        newhistory = bookBorrowHistory(name=name,borrowusr=borrowusr,borrowdate=borrowdate,returndate='')
        db.session.add(newborrow)
        db.session.add(newhistory)
        newdefault = bookDefaultRecord(name=name,borrowusr=borrowusr,borrowdate=borrowdate,shouldreturndate=shouldreturndate,number=borrownum,borrowtimestamp=timestamp,ispayfine=0,isreturnbook=0)
        db.session.add(newdefault)
        db.session.commit()
        return jsonify({"msg": "borrow book ok！", "number": remaining})

def _with_book_details(records):
    # 旧借阅只记录书名。同名多书或书目已删除时保留原借阅，不猜测 ISBN。
    names = {row["name"] for row in records if row["name"]}
    if not names:
        return records
    books = {}
    for book in bookitem.query.filter(bookitem.name.in_(names)).all():
        books[book.name] = None if book.name in books else {
            "key": book.bid, "name": book.name, "isbn": book.isbn, "author": book.author,
            "type": book.type, "publish": book.publish, "pubdate": book.pubdate,
            "intro": book.intro, "price": book.price, "number": book.number,
        }
    for row in records:
        row["book"] = books.get(row["name"])
    return records


@app.route('/borrowdata', methods=["GET"])
@cross_origin()
def borrowdata():
    history = request.args.get("history") == "true"
    model = bookBorrowHistory if history else bookBorrow
    records = []
    for row in model.query.filter_by(borrowusr=g.account.username).order_by(model.id.desc()).all():
        item = dict(id=row.id, key=row.id, name=row.name, borrowusr=row.borrowusr, borrowdate=row.borrowdate)
        if history:
            item.update(returndate=row.returndate)
        else:
            item.update(borrownum=row.borrownum, shouldreturndate=row.shouldreturndate,
                        ischecking=row.ischecking, returnnum=row.returnnum)
        records.append(item)
    return _with_book_details(records)

@app.route('/toreturn', methods=["POST"])
@cross_origin()
def toreturn():
    sth = request.json
    # print('json msg:', sth)
    borrowusr = sth['borrowusr']
    name = sth['name']
    returndate = sth['returndate']
    timestamp = sth['timestamp']
    returnnum = sth['returnnum']
    res1 = bookBorrow.query.filter(bookBorrow.borrowusr == borrowusr).all()
    for x in res1:
        if x.name == name:
            if x.borrownum >= 1:
                x.returnnum = 0
                x.ischecking = 0
                # x.borrownum = x.borrownum-1
            else:
                db.session.delete(x)
                # 当书尽数归还，记录已还书和最后的时间戳
                res3 = bookDefaultRecord.query.filter(bookDefaultRecord.name == name).all()
                for x in res3:
                    if x.borrowusr == borrowusr:
                        item = x
                item.isreturnbook = 1
                item.returntimestamp = timestamp

    db.session.commit()
    res2 = bookBorrowHistory.query.filter(bookBorrowHistory.borrowusr == borrowusr).all()
    for x in res2:
        if x.name == name:
            x.returndate = returndate
    db.session.commit()
    # 库存图书数量+returnnum
    res3 = bookitem.query.filter(bookitem.name == name).first()
    res3.number = res3.number+returnnum
    db.session.commit()
    return jsonify({"msg": "return ok！"})

# 归还前需要先审批
@app.route('/beforetoreturn', methods=["POST"])
@cross_origin()
def beforetoreturn():
    data = request.get_json()
    query = bookBorrow.query.filter_by(borrowusr=g.account.username, name=data.get("name"))
    if "id" in data:
        query = query.filter_by(id=data["id"])
    row = query.with_for_update().first()
    if (not row or not row.borrownum or row.borrownum < 1
            or data.get("expectedCount", row.borrownum) != row.borrownum
            or data.get("expectedPending", row.returnnum or 0) != (row.returnnum or 0)):
        db.session.rollback()
        return jsonify(msg="借阅状态已变化，请核对后再操作"), 409

    # 使用读者确认时的册数作为更新条件，重复提交不会扣减下一册。
    remaining, pending = row.borrownum - 1, (row.returnnum or 0) + 1
    changed = query.filter_by(id=row.id, borrownum=row.borrownum, returnnum=row.returnnum).update(
        {bookBorrow.borrownum: remaining, bookBorrow.returnnum: pending,
         bookBorrow.ischecking: 1}, synchronize_session=False)
    if not changed:
        db.session.rollback()
        return jsonify(msg="申请已处理，请核对最新状态"), 409
    db.session.commit()
    return jsonify(msg="apply return ok！", borrownum=remaining, returnnum=pending, ischecking=1)

@app.route('/denyreturn', methods=["POST"])
@cross_origin()
def denyreturn():
    sth = request.json
    borrowusr = sth['borrowusr']
    name = sth['name']
    res1 = bookBorrow.query.filter(bookBorrow.borrowusr == borrowusr).all()
    for x in res1:
        if x.name == name:
            x.borrownum = x.borrownum + x.returnnum
            x.ischecking = -1
            x.returnnum = 0

    db.session.commit()

    return jsonify({"msg": "apply return ok！"})

@app.route('/toaddnewbook', methods=["POST"])
@cross_origin()
def toaddnewbook():
    sth = request.json
    # print('msg:', sth)
    name = sth['name']
    author = sth['author']
    publish = sth['publish']
    isbn = sth['isbn']
    price = sth['price']
    number = sth['number']
    type = sth['type']
    intro = sth['intro']
    pubdate = sth['pubdate']
    newitem = booknewitem(name=name,author=author,publish=publish,isbn=isbn,price=price,number=number,type=type,intro=intro,pubdate=pubdate)
    db.session.add(newitem)
    db.session.commit()
    return jsonify({"msg": "add new book ok！"})

# 图书违约
@app.route('/defaultdata', methods=["GET"])
@cross_origin()
def defaultdata():
    records = bookDefaultRecord.query.filter_by(borrowusr=g.account.username).order_by(bookDefaultRecord.id.desc())
    return _with_book_details([
        dict(id=row.id, key=row.id, name=row.name, borrowusr=row.borrowusr,
             borrowdate=row.borrowdate, shouldreturndate=row.shouldreturndate, number=row.number,
             borrowtimestamp=row.borrowtimestamp, returntimestamp=row.returntimestamp,
             ispayfine=row.ispayfine, isreturnbook=row.isreturnbook)
        for row in records.all()
    ])

@app.route('/defaultpay', methods=["POST"])
@cross_origin()
def defaultpay():
    data = request.get_json()
    query = bookDefaultRecord.query.filter_by(borrowusr=g.account.username, name=data.get("name"))
    if "id" in data:
        query = query.filter_by(id=data["id"])
    rows = query.limit(2).all()
    if len(rows) != 1:
        return jsonify(msg="记录已变化，请刷新后核对"), 409

    # 模拟缴费只修改这一笔的状态，不能把同名图书的其他借阅一起标为已缴。
    changed = query.filter_by(id=rows[0].id, ispayfine=0).update(
        {bookDefaultRecord.ispayfine: 1}, synchronize_session=False)
    if not changed:
        db.session.rollback()
        return jsonify(msg="记录已处理，请核对最新状态"), 409
    db.session.commit()
    return jsonify(msg="pay default ok！", ispayfine=1)

# 留言板评论功能
@app.route('/mbcommentdata', methods=["GET"])
@cross_origin()
def messagebcdata():
    res1 = messageboardparentcomment.query.all()
    res2 = messageboardchildcomment.query.all()
    response = []
    for x in res1:
        item = {"id":x.id,'fromId': x.fromId, "content": x.content,"likeNum":x.likeNum,"createTime":x.createTime,"settop":x.settop,"child":[]}
        response.append(item)
    for x in res2:
        item = {"id":x.id,'fromId': x.fromId, "content": x.content,"commentId":x.commentId,"createTime":x.createTime}
        for x in response:
            if x['id'] == item['commentId']:
                x['child'].append(item)
    # print(response)
    return response

@app.route('/addmbcomment', methods=["POST"])
@cross_origin()
def addmbcomment():
    sth = request.json
    type = sth['type']
    if type=='parent':
        fromId = sth['fromId']
        content = sth['content']
        createTime = sth['createTime']
        likeNum = sth['likeNum']
        settop = sth['settop']
        nitem = messageboardparentcomment(fromId=fromId, content=content, likeNum=likeNum,settop=settop,
                                          createTime=createTime)
    elif type=='child':
        fromId = sth['fromId']
        content = sth['content']
        createTime = sth['createTime']
        commentId = sth['commentId']
        nitem = messageboardchildcomment(fromId=fromId, content=content, commentId=commentId,
                                          createTime=createTime)
    db.session.add(nitem)
    db.session.commit()
    return jsonify({"msg": "add comment ok！"})

@app.route('/mbcommentlike', methods=["POST"])
@cross_origin()
def mbcommentlike():
    sth = request.json
    type = sth['type']
    id = sth['id']
    res1 = messageboardparentcomment.query.all()
    for x in res1:
        if x.id==id and type=='like':
            x.likeNum=x.likeNum+1
        elif x.id==id and type=='unlike':
            x.likeNum = x.likeNum - 1
    db.session.commit()
    return jsonify({"msg": "like/unlike comment ok！"})

@app.route('/deletembcomment', methods=["POST"])
@cross_origin()
def deletembcomment():
    sth = request.json
    type = sth['type']
    createTime = sth['createTime']
    fromId = sth['fromId']
    if type=='parent':
        # 父评论直接根据id查找，前端生成的id与后端不匹配
        # 基于fromid和时间戳
        res1 = messageboardparentcomment.query.filter(messageboardparentcomment.fromId == fromId).all()
        for x in res1:
            if x.createTime == createTime:
                pid = x.id
                # 删除父评论下的子评论
                res2 = messageboardchildcomment.query.filter(messageboardchildcomment.commentId == pid).all()
                for y in res2:
                    db.session.delete(y)
                db.session.delete(x)

    elif type=='child':
        res3 = messageboardchildcomment.query.filter(messageboardchildcomment.fromId == fromId).all()
        for x in res3:
            if x.createTime == createTime:
                db.session.delete(x)

    db.session.commit()
    return jsonify({"msg": "delete comment ok！"})

@app.route('/settopmbcomment', methods=["POST"])
@cross_origin()
def settopmbcomment():
    sth = request.json
    createTime = sth['createTime']
    fromId = sth['fromId']
    # 前端id和后台id对应不上
    id = sth['id']
    settop = sth['settop']
    res1 = messageboardparentcomment.query.filter(messageboardparentcomment.fromId == fromId).all()
    for x in res1:
        if x.createTime == createTime:
            x.settop = settop
    db.session.commit()
    return jsonify({"msg": "un/set top comment ok！"})

# 留言板图片功能
@app.route('/mbuploadimages', methods=["POST"])
@cross_origin()
def mbuploadimages():
    file = request.files['file']
    _, ext = os.path.splitext(file.filename)
    new_filename = _ + ext
    # 获取当前文件所在的目录
    current_dir = os.path.dirname(os.path.abspath(__file__))
    # 拼接图片文件路径
    file_path = os.path.join(current_dir, '..','mbpics', new_filename)
    frontfilepath = 'http://127.0.0.1:5000/mbimages/'+new_filename
    if file:
        file.save(file_path)
        return jsonify({'success': True, 'url': frontfilepath})
    else:
        return jsonify({'success': False})

@app.route('/deletembpic/<filename>', methods=['DELETE'])
@cross_origin()
def delete_image(filename):
    current_dir = os.path.dirname(os.path.abspath(__file__))
    file_path = os.path.join(current_dir, '..', 'mbpics', filename)
    os.remove(file_path)
    return {'msg': 'success'}

# 用于留言板图片显示
@app.route('/mbimages/<filename>')
def get_mb_image(filename):
    # 获取当前文件所在的目录
    current_dir = os.path.dirname(os.path.abspath(__file__))
    # 拼接图片文件路径
    file_path = os.path.join(current_dir, '..','mbpics', filename)
    # 使用 Flask 的 send_file 函数来返回图片
    return send_file(file_path, mimetype='image/jpeg')

# 热门排行
@app.route('/hotborrowdata', methods=["GET"])
@cross_origin()
def hotborrowdata():
    res1 = bookBorrowHistory.query.all()
    booknamearray = []
    response = []
    for x in res1:
        booknamearray.append(x.name)
    # 取值唯一的数组
    uniquetagarray = list(set(booknamearray))
    dict1 = {}
    for x in booknamearray:
        dict1[x] = dict1.get(x, 0) + 1
    for x in uniquetagarray:
        subdict = dict([(key, dict1[key]) for key in [x]])
        # print(list(subdict.keys()))
        fridict = dict(type=list(subdict.keys())[0], value=list(subdict.values())[0])
        response.append(fridict)
    response.sort(key=getnum,reverse=True)
    if len(response)>10:
        response = response[:10]
    # 上述生成type和value的字典数据
    # 生成包含图书详细信息的数组
    newresponse = []
    for x in response:
        res1 = bookitem.query.filter(bookitem.name == x['type']).first()
        newitem = {"key":res1.bid,"name":res1.name, "value":x['value'],"author":res1.author, "publish":res1.publish, "isbn":res1.isbn, "price":res1.price, "number":res1.number, "type":res1.type,"intro":res1.intro, "pubdate":res1.pubdate}
        newresponse.append(newitem)
    # print(newresponse)
    return newresponse

@app.route('/hotcollectdata', methods=["GET"])
@cross_origin()
def hotcollectdata():
    res1 = bookCollect.query.all()
    booknamearray = []
    response = []
    for x in res1:
        res2 = bookitem.query.filter(bookitem.isbn == x.isbn).first()
        booknamearray.append(res2.name)
    # 取值唯一的数组
    uniquetagarray = list(set(booknamearray))
    dict1 = {}
    for x in booknamearray:
        dict1[x] = dict1.get(x, 0) + 1
    for x in uniquetagarray:
        subdict = dict([(key, dict1[key]) for key in [x]])
        # print(list(subdict.keys()))
        fridict = dict(type=list(subdict.keys())[0], value=list(subdict.values())[0])
        response.append(fridict)
    response.sort(key=getnum,reverse=True)
    if len(response)>10:
        response = response[:10]
    # 上述生成type和value的字典数据
    # 生成包含图书详细信息的数组
    newresponse = []
    for x in response:
        res1 = bookitem.query.filter(bookitem.name == x['type']).first()
        newitem = {"key": res1.bid, "name": res1.name, "value": x['value'], "author": res1.author,
                       "publish": res1.publish, "isbn": res1.isbn, "price": res1.price, "number": res1.number,
                       "type": res1.type, "intro": res1.intro, "pubdate": res1.pubdate}
        newresponse.append(newitem)
    # print(newresponse)
    return newresponse

# 新书速递
@app.route('/newbookrecommenddata', methods=["GET"])
@cross_origin()
def newbookrecommenddata():
    res1 = bookitem.query.order_by(bookitem.bid.desc()).limit(3).all()
    response = []
    for x in res1:
        newitem = {"key": x.bid, "name": x.name,"author": x.author,
                   "publish": x.publish, "isbn": x.isbn, "price": x.price, "number": x.number,
                   "type": x.type, "intro": x.intro, "pubdate": x.pubdate}
        response.append(newitem)
    # print(response)
    return response

# -----------------------------------------------------

# 管理员类路由----------------------------------------
@app.route('/usrdata', methods=["GET"])
@cross_origin()
def usrdata():
    res1 = normalusr.query.all()
    response = []
    for x in res1:
        res2 = usrinfo.query.filter(usrinfo.username == x.username).all()
        for y in res2:
            tagarray = []
            bookarray = []
            # 统计借阅历史
            res1 = bookBorrowHistory.query.filter(bookBorrowHistory.borrowusr == y.username).all()
            for x in res1:
                bookarray.append(x.name)
            # 统计收藏信息
            res2 = bookCollect.query.filter(bookCollect.username == y.username).all()
            for x in res2:
                res3 = bookitem.query.filter(bookitem.isbn == x.isbn).first()
                bookarray.append(res3.name)
            # 统计所有标签
            for x in bookarray:
                res4 = bookitem.query.filter(bookitem.name == x).first()
                tagarray.append(res4.type)
            # print(bookarray)
            # print(tagarray)
            # 计算出数量最多的3个标签
            dict = {}
            tag = []
            for x in tagarray:
                dict[x] = dict.get(x, 0) + 1
            # print(dict)
            if len(dict) > 3:
                while (len(tag) < 3):
                    tag.append(max(dict, key=dict.get))
                    dict.pop(max(dict, key=dict.get))
            else:
                for key in dict:
                    tag.append(key)
            # print(tag)
            # 取偏好的最大值
            if len(tag):
                liketag=tag[0]
            else:
                liketag =''
            item = {"id":y.uid,"key":y.uid,"username":y.username,"tel":y.tel,"sex":y.sex,"intro":y.intro,"like":liketag}
            response.append(item)
    return response

@app.route('/usrsexdata', methods=["GET"])
@cross_origin()
def usrsexdata():
    res1 = normalusr.query.all()
    response = []
    sexarray = []
    for x in res1:
        res2 = usrinfo.query.filter(usrinfo.username == x.username).all()
        for y in res2:
            sexarray.append(y.sex)
    # print(sexarray)
    dict1={}
    for x in sexarray:
        dict1[x] = dict1.get(x, 0) + 1
    # 取值唯一的数组
    uniquetagarray = list(set(sexarray))
    # 拆分字典，每个取值为一个字典并保存在数组中
    for x in uniquetagarray:
        subdict = dict([(key, dict1[key]) for key in [x]])
        # print(list(subdict.keys()))
        fridict = dict(type=list(subdict.keys())[0], value=list(subdict.values())[0])
        response.append(fridict)
    # print(response)
    return response


@app.route('/usrcollectdata', methods=["GET"])
@cross_origin()
def usrcollectdata():
    res1 = bookCollect.query.all()
    response = []
    for x in res1:
        res2 = bookitem.query.filter(bookitem.isbn == x.isbn).first()
        item = {"key":random.random(),"username":x.username,"name":res2.name,"author":res2.author}
        response.append(item)
    # print(response)
    return response

@app.route('/usrcollectanalysisdata', methods=["GET"])
@cross_origin()
def usrcollectanalysisdata():
    res1 = bookCollect.query.all()
    booknamearray = []
    response = []
    for x in res1:
        res2 = bookitem.query.filter(bookitem.isbn == x.isbn).first()
        booknamearray.append(res2.name)
    # 取值唯一的数组
    uniquetagarray = list(set(booknamearray))
    dict1 = {}
    for x in booknamearray:
        dict1[x] = dict1.get(x, 0) + 1
    for x in uniquetagarray:
        subdict = dict([(key, dict1[key]) for key in [x]])
        # print(list(subdict.keys()))
        fridict = dict(type=list(subdict.keys())[0], value=list(subdict.values())[0])
        response.append(fridict)
    response.sort(key=getnum,reverse=True)
    if len(response)>10:
        response = response[:10]
    print(response)
    return response

# 排序函数
def getnum(e):
    return e['value']

# 用户借阅数据
@app.route('/usrborrowlistdata', methods=["GET"])
@cross_origin()
def usrborrowlistdata():
    res1 = bookBorrow.query.all()
    response = []
    for x in res1:
        res2 = bookDefaultRecord.query.filter(bookDefaultRecord.borrowusr == x.borrowusr).all()
        for y in res2:
            if y.name == x.name:
                item = {"id":x.id,"key":x.id,"name":x.name,"borrowusr":x.borrowusr,"borrowdate":x.borrowdate,"borrownum":x.borrownum,
                        "shouldreturndate":x.shouldreturndate,"ischecking":x.ischecking,"returnnum":x.returnnum,
                        "ispayfine":y.ispayfine,"borrowtimestamp":y.borrowtimestamp}
                response.append(item)
    # print(response)
    return response

@app.route('/usrborrowdata', methods=["GET"])
@cross_origin()
def usrborrowdata():
    res1 = bookBorrowHistory.query.all()
    response = []
    for x in res1:
        item = {"key":x.id,"borrowusr":x.borrowusr,"name":x.name,"borrowdate":x.borrowdate,"returndate":x.returndate}
        response.append(item)
    # print(response)
    return response

@app.route('/usrborrowanalysisdata', methods=["GET"])
@cross_origin()
def usrborrowanalysisdata():
    res1 = bookBorrowHistory.query.all()
    booknamearray = []
    response = []
    for x in res1:
        booknamearray.append(x.name)
    # 取值唯一的数组
    uniquetagarray = list(set(booknamearray))
    dict1 = {}
    for x in booknamearray:
        dict1[x] = dict1.get(x, 0) + 1
    for x in uniquetagarray:
        subdict = dict([(key, dict1[key]) for key in [x]])
        # print(list(subdict.keys()))
        fridict = dict(type=list(subdict.keys())[0], value=list(subdict.values())[0])
        response.append(fridict)
    response.sort(key=getnum,reverse=True)
    if len(response)>10:
        response = response[:10]
    # print(response)
    return response

@app.route('/toeditusr', methods=["POST"])
@cross_origin()
def toeditusr():
    sth = request.json
    # print('json msg:', sth)
    username = sth['username']
    sex = sth['sex']
    tel = sth['tel']
    intro = sth['intro']
    res1 = usrinfo.query.filter(usrinfo.username == username).first()
    res1.sex = sex
    res1.tel = tel
    res1.intro = intro
    db.session.commit()
    return jsonify({"msg": "edit usr ok！"})

@app.route('/todelusr', methods=["POST"])
@cross_origin()
def todelusr():
    sth = request.json
    # print('json msg:', sth)
    username = sth['username']
    res1 = usrinfo.query.filter(usrinfo.username == username).first()
    db.session.delete(res1)
    res2 = bookBorrowHistory.query.filter(bookBorrowHistory.borrowusr == username).all()
    for x in res2:
        db.session.delete(x)
    res3 = bookBorrow.query.filter(bookBorrow.borrowusr == username).all()
    for x in res3:
        db.session.delete(x)
    res4 = bookCollect.query.filter(bookCollect.username == username).all()
    for x in res4:
        db.session.delete(x)
    db.session.commit()
    return jsonify({"msg": "delete usr ok！"})

@app.route('/newbookdata', methods=["GET"])
@cross_origin()
def newbookdata():
    res1 = booknewitem.query.all()
    response = []
    for x in res1:
        item = {"key":x.bid,"name":x.name, "author":x.author, "publish":x.publish, "isbn":x.isbn, "price":x.price, "number":x.number, "type":x.type,"intro":x.intro, "pubdate":x.pubdate}
        response.append(item)
    return response

@app.route('/newbookaction', methods=["POST"])
@cross_origin()
def newbookaction():
    sth = request.json
    # print('json msg:', sth)
    name = sth['name']
    action = sth['action']
    if action=='ok':
        res1 = booknewitem.query.filter(booknewitem.name == name).first()
        newitem = bookitem(name=name, author=res1.author, publish=res1.publish, isbn=res1.isbn, price=res1.price, number=res1.number,type=res1.type,intro=res1.intro, pubdate=res1.pubdate)
        db.session.add(newitem)
        db.session.delete(res1)
    elif action=='no':
        res3 = booknewitem.query.filter(booknewitem.name == name).first()
        db.session.delete(res3)
    db.session.commit()
    return jsonify({"msg": "action ok！"})

@app.route('/delbook', methods=["POST"])
@cross_origin()
def delbook():
    sth = request.json
    # print('json msg:', sth)
    isbn = sth['isbn']
    name = sth['name']
    res1 = bookitem.query.filter(bookitem.isbn == isbn).first()
    # print(res1.name)
    db.session.delete(res1)
    res2 = bookBorrowHistory.query.filter(bookBorrowHistory.name == name).all()
    for x in res2:
        db.session.delete(x)
    res3 = bookBorrow.query.filter(bookBorrow.name == name).all()
    for x in res3:
        db.session.delete(x)
    res4 = bookCollect.query.filter(bookCollect.isbn == isbn).all()
    for x in res4:
        db.session.delete(x)
    db.session.commit()
    return jsonify({"msg": "delete book ok！"})

@app.route('/toeditbook', methods=["POST"])
@cross_origin()
def toeditbook():
    sth = request.json
    # print('json msg:', sth)
    name = sth['name']
    author = sth['author']
    intro = sth['intro']
    isbn = sth['isbn']
    number = sth['number']
    price = sth['price']
    type = sth['type']
    pubdate = sth['pubdate']
    publish = sth['publish']
    # isbn默认无误，作为图书的唯一标识
    res1 = bookitem.query.filter(bookitem.isbn == isbn).first()
    res1.name = name
    res1.author = author
    res1.intro = intro
    res1.number = number
    res1.price = price
    res1.type = type
    res1.pubdate = pubdate
    res1.publish = publish
    db.session.commit()
    return jsonify({"msg": "edit book ok！"})

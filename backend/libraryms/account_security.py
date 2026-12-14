"""凭证与读者资料分开，以登录角色和账号主键标识所有者。"""

import hmac
import secrets

from sqlalchemy import event
from sqlalchemy.orm import deferred
from werkzeug.security import check_password_hash, generate_password_hash

from libraryms import app, db
from libraryms.models import adminusr, normalusr
from libraryms.collection_date import CollectionDate


class AccountSecurity(db.Model):
    __tablename__ = "account_security"
    role = db.Column(db.String(8), primary_key=True)
    account_id = db.Column(db.Integer, primary_key=True)
    password_hash = db.Column(db.String(255), nullable=False)
    version = db.Column(db.String(32), nullable=False)
    avatar = deferred(db.Column(db.LargeBinary))


@app.cli.command("init-accounts")
def init_accounts():
    """补建账户和收藏日期表，不改写已有用户及收藏。"""
    AccountSecurity.__table__.create(db.engine, checkfirst=True)
    CollectionDate.__table__.create(db.engine, checkfirst=True)


def account_key(account):
    return ("admin", account.aid) if isinstance(account, adminusr) else ("reader", account.nid)


def hash_password(password):
    return generate_password_hash(password, method="pbkdf2:sha256:600000", salt_length=16)


@event.listens_for(normalusr, "before_insert")
@event.listens_for(adminusr, "before_insert")
def prepare_password(mapper, connection, account):
    # 注册和初始化示例账号都走同一条路径。无密码的模拟读者仍不能登录。
    if account.password:
        account._new_hash = hash_password(account.password)
        account.password = None


@event.listens_for(normalusr, "after_insert")
@event.listens_for(adminusr, "after_insert")
def save_password(mapper, connection, account):
    digest = getattr(account, "_new_hash", None)
    if digest:
        role, account_id = account_key(account)
        connection.execute(AccountSecurity.__table__.insert().values(
            role=role, account_id=account_id, password_hash=digest, version=secrets.token_hex(16)))
        del account._new_hash


def authenticate(account, password):
    if not account or not isinstance(password, str) or not password or len(password) > 128:
        return None
    role, uid = account_key(account)
    state = db.session.get(AccountSecurity, (role, uid))
    if state:
        return state if check_password_hash(state.password_hash, password) else None

    # 仅迁移通过验证的旧账号；同一事务写入哈希、清空旧字段。
    if not account.password or not hmac.compare_digest(account.password.encode(), password.encode()):
        return None
    state = AccountSecurity(role=role, account_id=uid, password_hash=hash_password(password),
                            version=secrets.token_hex(16))
    account.password = None
    db.session.add(state)
    db.session.commit()
    return state

"""只记录实际加入书架的日期，不为已有收藏推算日期。"""
from datetime import datetime, timedelta, timezone

from libraryms import db
from libraryms.models import bookCollect


class CollectionDate(db.Model):
    __tablename__ = "collection_date"
    collection_id = db.Column(db.Integer, db.ForeignKey(bookCollect.id, ondelete="CASCADE"),
                              primary_key=True, autoincrement=False)
    saved_on = db.Column(db.Date, nullable=False)
    collection = db.relationship(bookCollect, backref=db.backref(
        "date_record", uselist=False, cascade="all, delete-orphan"))


def new_collection(username, isbn):
    record = bookCollect(username=username, isbn=isbn)
    record.date_record = CollectionDate(saved_on=datetime.now(timezone(timedelta(hours=8))).date())
    return record

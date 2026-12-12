from libraryms import app as flask_app
from libraryms.models import bookitem
from schemas.book import BookResponse, SearchField


SEARCH_COLUMNS = {
    SearchField.NAME: bookitem.name,
    SearchField.AUTHOR: bookitem.author,
    SearchField.ISBN: bookitem.isbn,
    SearchField.TYPE: bookitem.type,
    SearchField.PUBLISHER: bookitem.publish,
}


def search_books(keyword: str, field: SearchField) -> list[BookResponse]:
    column = SEARCH_COLUMNS[field]
    with flask_app.app_context():
        books = (
            bookitem.query.filter(column.contains(keyword, autoescape=True))
            .order_by(bookitem.bid)
            .all()
        )
        return [BookResponse.model_validate(book) for book in books]

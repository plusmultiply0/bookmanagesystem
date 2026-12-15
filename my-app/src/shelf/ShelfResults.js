import { useRef, useState } from 'react';
import { Pagination } from 'antd';
import { CalendarOutlined } from '@ant-design/icons';
import BookItem from '../preview/BookItem';
import './ShelfResults.css';

const pageSize = 12;

function SavedOn({ date }) {
    return (
        <div className="shelf-date">
            <CalendarOutlined aria-hidden="true" />
            {date ? <time dateTime={date}>{date} 收藏</time> : '收藏日期未知'}
        </div>
    );
}

export default function ShelfResults({ books, actions, grid, borrowed, term }) {
    const [page, setPage] = useState(1);
    const results = useRef(null);
    const current = Math.min(page, Math.max(1, Math.ceil(books.length / pageSize)));
    const start = (current - 1) * pageSize;
    return (
        <section className="shelf-results" ref={results} aria-label="收藏书目">
            <div className={grid ? 'catalog-grid' : 'catalog-rows'}>
                {books.slice(start, start + pageSize).map(book => (
                    <BookItem key={book.isbn || book.key} book={book} compact={!grid} term={term} actions={actions(book)}>
                        <div className="shelf-meta">
                            <SavedOn date={book.savedOn} />
                            {borrowed?.has(book.name) && <span className="shelf-reading">在借</span>}
                        </div>
                    </BookItem>
                ))}
            </div>
            <Pagination className="catalog-pagination" current={current} pageSize={pageSize} total={books.length}
                hideOnSinglePage showSizeChanger={false} onChange={next => {
                    setPage(next);
                    results.current?.scrollIntoView?.({ block: 'start' });
                }} />
        </section>
    );
}

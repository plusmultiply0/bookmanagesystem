import { useState } from 'react';
import { ReadOutlined } from '@ant-design/icons';
import { baseURL } from '../api/books';
import './BookItem.css';

export function BookCover({ book }) {
    const [missing, setMissing] = useState(null);
    return (
        <span className="book-jacket">
            {!book.isbn || missing === book.isbn
                ? <span className="jacket-placeholder"><ReadOutlined />{book.name || '未命名'}</span>
                : <img loading="lazy" decoding="async" alt={book.name || '图书封面'} src={baseURL + '/images/' + encodeURIComponent(book.isbn) + '.jpg'}
                    onError={() => setMissing(book.isbn)} />}
        </span>
    );
}

export function Availability({ number }) {
    if (number == null) return <span className="stock empty">库存未知</span>;
    if (number <= 0) return <span className="stock empty">已借完</span>;
    return <span className={number === 1 ? 'stock low' : 'stock'}>
        {number === 1 ? '仅剩 1 本' : `可借 ${number} 本`}
    </span>;
}

function Highlight({ value, term }) {
    if (!term || !value) return value;
    const index = value.toLowerCase().indexOf(term.toLowerCase());
    if (index < 0) return value;
    const end = index + term.length;
    return <>{value.slice(0, index)}<mark>{value.slice(index, end)}</mark>{value.slice(end)}</>;
}

export default function BookItem({ book, term, actions, compact, children }) {
    return (
        <article className="catalog-item">
            <div className="jacket-stage"><BookCover book={book} /></div>
            <div className="item-copy">
                <h3 title={book.name}><Highlight value={book.name || '未命名'} term={term} /></h3>
                <p title={book.author}><Highlight value={book.author || '作者未详'} term={term} /></p>
                {compact && <p className="item-data">
                    <Highlight value={[book.publish, book.pubdate, book.isbn && 'ISBN ' + book.isbn].filter(Boolean).join(' · ')}
                        term={term} />
                </p>}
                <div className="item-meta">
                    {book.type && <span className="book-tag"><Highlight value={book.type} term={term} /></span>}
                    <Availability number={book.number} />
                </div>
                {children}
            </div>
            <div className="item-actions">{actions}</div>
        </article>
    );
}

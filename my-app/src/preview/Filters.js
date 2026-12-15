import { activeBook } from '../loans/active';
import { useMemo, useState } from 'react';
import { DownOutlined, UpOutlined } from '@ant-design/icons';
import './Filters.css';

export const defaults = { category: '', stock: '', sort: '' };

function publication(book) {
    const [year, month = 0, day = 0] = String(book.pubdate || '').split(/\D+/).map(Number);
    return year * 10000 + month * 100 + day;
}

export function filterBooks(books, { category, stock, sort }, personal) {
    const result = books.filter(book => {
        if (category && book.type !== category) return false;
        if (stock === 'available') return book.number > 0;
        if (stock === 'empty') return book.number === 0;
        if (stock === 'saved') return personal?.saved?.has(book.isbn);
        if (stock === 'borrowed') return activeBook(personal?.borrowed, book);
        return true;
    });
    if (sort === 'arrival') result.sort((a, b) => b.key - a.key);
    if (sort === 'date') result.sort((a, b) => publication(b) - publication(a));
    if (sort === 'stock') result.sort((a, b) => b.number - a.number);
    return result;
}

export default function Filters({ books, count, filters, onChange, ranked, personal, children }) {
    const [expanded, setExpanded] = useState(false);
    const categories = useMemo(() => [...new Set(books.map(book => book.type).filter(Boolean))], [books]);
    const visible = expanded ? categories : categories.slice(0, 8);
    if (filters.category && !visible.includes(filters.category)) visible.push(filters.category);

    return (
        <div className="catalog-filters">
            {categories.length > 0 && <div className="category-line" role="group" aria-label="图书分类">
                {['', ...visible].map(category => (
                    <button key={category} aria-pressed={filters.category === category}
                        onClick={() => onChange({ ...filters, category })}>{category || '全部分类'}</button>
                ))}
                {categories.length > 8 && <button aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
                    {expanded ? <>收起 <UpOutlined /></> : <>更多 <DownOutlined /></>}
                </button>}
            </div>}
            <div className="catalog-toolbar">
                <span role="status">共 <strong>{count}</strong> 本图书</span>
                <select aria-label="馆藏状态" value={filters.stock}
                    onChange={e => onChange({ ...filters, stock: e.target.value })}>
                    <option value="">全部状态</option>
                    <option value="available">仅看可借</option>
                    <option value="empty">已借完</option>
                    {personal && <>
                        <option value="saved" disabled={!personal.saved}>我的收藏</option>
                        <option value="borrowed" disabled={!personal.borrowed}>当前在借</option>
                    </>}
                </select>
                <select aria-label="排序方式" value={filters.sort}
                    onChange={e => onChange({ ...filters, sort: e.target.value })}>
                    <option value="">{ranked ? '相关性排序' : '默认排序'}</option>
                    <option value="arrival">最新入馆</option>
                    <option value="date">出版时间</option>
                    <option value="stock">可借数量</option>
                </select>
                {children}
            </div>
        </div>
    );
}

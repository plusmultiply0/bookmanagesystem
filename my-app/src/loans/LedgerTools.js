import { useState } from 'react';
import { SearchOutlined, ReloadOutlined } from '@ant-design/icons';
import { day } from './loanDates';
import { searchShelf } from '../shelf/query';
import './LedgerTools.css';

export function useLedger() {
    const [q, set] = useState({ status: 'all' });
    const change = patch => set(prev => ({ ...prev, ...patch }));
    const clear = () => set({ status: 'all' });
    const filtered = Object.entries(q).some(([k, v]) => v && k !== 'order' && k !== 'compact' && !(k === 'status' && v === 'all'));
    const show = patch => set({ status: 'all', ...patch });
    return { q, change, clear, filtered, show };
}

export function matches(rows, q) {
    if (q.year || q.month) rows = rows.filter(row => {
        if (day(row.borrowdate) == null) return false;
        const [year, month] = row.borrowdate.split('-');
        return (!q.year || q.year === year) && (!q.month || Number(q.month) === Number(month));
    });
    if (q.category) rows = rows.filter(row => row.book?.type?.trim() === q.category);
    const term = q.keyword?.normalize('NFKC').trim().toLowerCase();
    if (!term) return rows;
    const found = searchShelf(rows.map(row => ({ name: row.name?.normalize('NFKC'),
        author: row.book?.author?.normalize('NFKC'), isbn: String(row.book?.isbn ?? '').normalize('NFKC'), row })),
        q.field || 'all', term);
    return found.map(item => item.row);
}

export function Categories({ ledger, rows }) {
    const values = [...new Set(rows.map(row => row.book?.type?.trim()).filter(Boolean))].sort();
    const selected = ledger.q.category;
    if (selected && !values.includes(selected)) values.push(selected);
    return <Choice ledger={ledger} field="category" label="图书分类"
        options={new Map([['', '全部分类'], ...values.map(value => [value, value])])} />;
}

export function Choice({ ledger: { q, change }, field, label, options }) {
    const items = options instanceof Map ? [...options] : Object.entries(options);
    return (
        <select aria-label={label} value={q[field] ?? items[0][0]}
            onChange={e => change({ [field]: e.target.value })}>
            {items.map(([value, title]) => <option key={value} value={value}>{title}</option>)}
        </select>
    );
}

export default function LedgerTools({ ledger, children, fields }) {
    const { q, change, clear } = ledger;
    return (
        <div className="ledger-tools" role="search" aria-label="筛选借阅记录">
            <label className="ledger-search">
                {fields ? <Choice ledger={ledger} field="field" label="检索范围"
                    options={{ '': '综合', name: '书名', author: '作者', isbn: 'ISBN' }} /> : <SearchOutlined aria-hidden="true" />}
                <input type="search" aria-label="搜索书名、作者或 ISBN" placeholder="搜索书名、作者或 ISBN"
                    value={q.keyword || ''} onChange={e => change({ keyword: e.target.value })} />
            </label>
            {children}
            <button className="ledger-reset" type="button" onClick={clear}><ReloadOutlined />重置</button>
        </div>
    );
}

export function Period({ ledger, rows }) {
    const years = new Set(rows.filter(row => day(row.borrowdate) != null).map(row => row.borrowdate.slice(0, 4)));
    if (ledger.q.year) years.add(ledger.q.year);
    const months = Array.from({ length: 12 }, (_, i) => [String(i + 1), i + 1 + ' 月']);
    return <>
        <Choice field="year" label="借出年份" ledger={ledger}
            options={new Map([['', '全部年份'], ...[...years].sort().reverse().map(y => [y, y + ' 年'])])} />
        <Choice field="month" label="借出月份" ledger={ledger} options={new Map([['', '全部月份'], ...months])} />
    </>;
}

import { useEffect, useState } from 'react';
import { SearchOutlined, ReloadOutlined, FilterOutlined } from '@ant-design/icons';
import { Link, useLocation } from 'react-router-dom';
import { day } from './loanDates';
import { searchShelf } from '../shelf/query';
import './LedgerTools.css';

const statuses = {
    current: ['all', 'normal', 'late', 'soon', 'pending', 'rejected', 'unknown'],
    history: ['all', 'open', 'returned'],
    bills: ['all', 'open', 'unpaid', 'paid'],
};

function restore(key, section) {
    const value = { status: 'all', page: 1 };
    try {
        const saved = JSON.parse(sessionStorage.getItem(key));
        if (Number.isSafeInteger(saved?.page) && saved.page > 0) value.page = saved.page;
        if (statuses[section].includes(saved?.status)) value.status = saved.status;
        if (['name', 'author', 'isbn'].includes(saved?.field)) value.field = saved.field;
        if (['due', 'newest', 'oldest', 'remaining', 'amount', 'low', 'days', 'shortest'].includes(saved?.order)) {
            value.order = saved.order;
        }
        for (const field of ['keyword', 'category', 'year', 'month', 'returned', 'date']) {
            if (typeof saved?.[field] === 'string') value[field] = saved[field];
        }
        value.compact = localStorage.getItem(key + '.compact') === 'yes';
    } catch {
        // 存储不可用时仍支持当前页面内操作。
    }
    return value;
}

export function useLedger(username, section) {
    const key = 'loans.v2.' + section + '.' + username;
    const { state } = useLocation();
    const [q, set] = useState(() => {
        const saved = restore(key, section);
        const target = state?.loanTarget;
        return target?.name && target.reader === username
            ? { status: 'all', page: 1, compact: saved.compact, target } : saved;
    });
    useEffect(() => {
        try {
            if (!q.target) sessionStorage.setItem(key, JSON.stringify(q));
            if (section === 'history') localStorage.setItem(key + '.compact', q.compact ? 'yes' : 'no');
        } catch {
            // 浏览器可能禁用存储。
        }
    }, [q, key, section]);
    const change = patch => set(prev => ({ ...prev, page: 'compact' in patch ? prev.page : 1, ...patch }));
    const show = patch => set({ compact: q.compact, status: 'all', page: 1, ...patch });
    const clear = () => show({});
    const filtered = Object.entries(q).some(([k, v]) => v && !['order', 'compact', 'page'].includes(k)
        && !(k === 'status' && v === 'all'));
    const { page, ...criteria } = q;
    return { q, change, clear, filtered, show, page, criteria: JSON.stringify(criteria) };
}

export function matches(rows, q) {
    if (q.target) rows = related(rows, q.target);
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
    const [expanded, expand] = useState(false);
    const count = ['order', 'category', 'year', 'month', 'returned', 'status']
        .filter(key => q[key] && (key !== 'status' || q.status !== 'all')).length;
    return (
        <div className="ledger-tools" role="search" aria-label="筛选借阅记录">
            <div className="ledger-search">
                {fields ? <Choice ledger={ledger} field="field" label="检索范围"
                    options={{ '': '综合', name: '书名', author: '作者', isbn: 'ISBN' }} /> : <SearchOutlined aria-hidden="true" />}
                <input type="search" aria-label="搜索书名、作者或 ISBN" placeholder="搜索书名、作者或 ISBN"
                    value={q.keyword || ''} onChange={e => change({ keyword: e.target.value })} />
            </div>
            <button type="button" className="ledger-expand" aria-expanded={expanded} aria-controls="ledger-filters"
                onClick={() => expand(!expanded)}>
                <FilterOutlined />{expanded ? '收起筛选' : '筛选与排序'}{count > 0 && ' · ' + count}
            </button>
            <div id="ledger-filters" className={'ledger-filters' + (expanded ? ' expanded' : '')}>{children}</div>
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

function related(rows, target) {
    if (target.loan_id) return rows.filter(row => row.loan_id === target.loan_id);
    const same = rows.filter(row => row.name === target.name);
    const date = day(target.borrowdate);
    const exact = date == null ? [] : same.filter(row => day(row.borrowdate) === date);
    return exact.length ? exact : same;
}

export function RelatedLink({ to, row, children, className }) {
    const loanTarget = { loan_id: row.loan_id, reader: localStorage.getItem('loggedUser'), name: row.name, borrowdate: row.borrowdate };
    return <Link to={to} state={{ loanTarget }} className={className}>{children}</Link>;
}

export function TargetNote({ ledger, rows }) {
    const target = ledger.q.target;
    if (!target) return null;
    const candidates = related(rows, target);
    const date = day(target.borrowdate);
    const sameDate = date != null && candidates.some(row => day(row.borrowdate) === date);
    const info = candidates.length === 0 ? '暂无关联记录'
        : target.loan_id ? '流水 ' + target.loan_id.slice(-8)
        : !sameDate ? '仅匹配到同名记录，请核对借出日期'
            : target.borrowdate + ' 借出' + (candidates.length > 1 ? ' · 多条匹配，请核对' : '');
    return <div className="ledger-target">
        <span>《{target.name}》 · {info}</span>
        <button type="button" onClick={ledger.clear}>退出定位</button>
    </div>;
}

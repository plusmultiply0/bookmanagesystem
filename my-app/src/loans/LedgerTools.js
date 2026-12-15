import { useState } from 'react';
import { SearchOutlined, ReloadOutlined } from '@ant-design/icons';
import { searchShelf } from '../shelf/query';
import './LedgerTools.css';

export function useLedger() {
    const [q, set] = useState({ status: 'all' });
    const change = patch => set(prev => ({ ...prev, ...patch }));
    const clear = () => set({ status: 'all' });
    const filtered = Object.entries(q).some(([k, v]) => v && k !== 'order' && !(k === 'status' && v === 'all'));
    return { q, change, clear, filtered };
}

export function matches(rows, q) {
    const term = q.keyword?.normalize('NFKC').trim().toLowerCase();
    if (!term) return rows;
    const found = searchShelf(rows.map(row => ({ name: row.name?.normalize('NFKC'),
        author: row.book?.author?.normalize('NFKC'), isbn: String(row.book?.isbn ?? '').normalize('NFKC'), row })),
        q.field || 'all', term);
    return found.map(item => item.row);
}

export function Choice({ ledger: { q, change }, field, label, options }) {
    return (
        <select aria-label={label} value={q[field] ?? Object.keys(options)[0]}
            onChange={e => change({ [field]: e.target.value })}>
            {Object.entries(options).map(([value, title]) => <option key={value} value={value}>{title}</option>)}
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

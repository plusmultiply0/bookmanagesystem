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
    const term = q.keyword?.trim().toLowerCase();
    if (!term) return rows;
    const found = searchShelf(rows.map(row => ({ name: row.name, author: row.book?.author,
        isbn: row.book?.isbn, row })), 'all', term);
    return found.map(item => item.row);
}

export default function LedgerTools({ ledger, children }) {
    const { q, change, clear } = ledger;
    return (
        <div className="ledger-tools" role="search" aria-label="筛选借阅记录">
            <label className="ledger-search">
                <SearchOutlined aria-hidden="true" />
                <input type="search" aria-label="搜索书名、作者或 ISBN" placeholder="搜索书名、作者或 ISBN"
                    value={q.keyword || ''} onChange={e => change({ keyword: e.target.value })} />
            </label>
            {children}
            <button className="ledger-reset" type="button" onClick={clear}><ReloadOutlined />重置</button>
        </div>
    );
}

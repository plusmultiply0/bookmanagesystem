import { useRef, useState } from 'react';
import { Pagination } from 'antd';

export default function Pages({ rows, children }) {
    const [page, setPage] = useState(1);
    const top = useRef(null);
    const size = 8;
    const current = Math.min(page, Math.max(1, Math.ceil(rows.length / size)));
    return (
        <div ref={top} className="ledger-pages">
            {children(rows.slice((current - 1) * size, current * size))}
            <Pagination className="catalog-pagination" hideOnSinglePage showSizeChanger={false}
                current={current} total={rows.length} pageSize={size} onChange={value => {
                    setPage(value);
                    top.current?.scrollIntoView?.({ block: 'start' });
                }} />
        </div>
    );
}

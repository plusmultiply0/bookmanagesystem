import { BookCover } from '../preview/BookItem';
import BookDetail from '../preview/BookDetail';
import { Badge } from './Summary';
import './LoanBook.css';

export function Cover({ row }) {
    return <div className="ledger-cover"><BookCover book={row.book || { name: row.name }} /></div>;
}

export function Details({ row }) {
    return row.book ? <BookDetail book={row.book} /> : null;
}

export function BookTitle({ row }) {
    return (
        <div className="ledger-title">
            <h3>{row.name || '书名未记录'}</h3>
            <p>{[row.book?.author, row.book?.type].filter(Boolean).join(' · ') || '暂无书目信息'}</p>
        </div>
    );
}

export function LoanBook({ row, children }) {
    const { state } = row;
    return (
        <article className="loan-card">
            <Cover row={row} />
            <div className="loan-copy">
                <BookTitle row={row} />
                <div className="loan-counts">
                    <span>在借 {state.count} 册</span>
                    {state.pending > 0 && <Badge tone="blue">待审核 {state.pending} 册</Badge>}
                    {state.rejected && <Badge tone="red">审核未通过</Badge>}
                </div>
            </div>
            <div className="loan-term">
                <div>借阅日期 {row.borrowdate || '未知'}</div>
                <div>应还日期 {row.shouldreturndate || '未知'}</div>
            </div>
            <div className="ledger-actions">
                <Details row={row} />
                {children}
            </div>
        </article>
    );
}

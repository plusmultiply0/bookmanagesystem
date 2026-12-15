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
            {row.loan_id && <small className="loan-serial" title={row.loan_id}>流水 {row.loan_id.slice(-8)}</small>}
            {row.issue && <p className="loan-review-note">待核对 · {row.issue}</p>}
            <p>{[row.book?.author, row.book?.type].filter(Boolean).join(' · ') || '暂无书目信息'}</p>
        </div>
    );
}

function LoanTerm({ row }) {
    const { kind, count, text, progress } = row.state;
    const tone = { late: 'red', soon: 'amber', normal: 'green', unknown: 'gray' }[kind];
    return (
        <div className={'loan-term ' + tone}>
            <div className="loan-deadline">
                <strong>应还 {row.shouldreturndate || '未知'}</strong>
                {count > 0 && <Badge tone={tone}>{text}</Badge>}
            </div>
            {count > 0 && progress != null && (
                <div className="loan-track" role="progressbar" aria-label="已用借期"
                    aria-valuenow={Math.round(progress)} aria-valuetext={text}>
                    <span style={{ width: progress + '%' }} />
                </div>
            )}
            <span>借出 {row.borrowdate || '日期未知'}</span>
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
                    {state.count > 0 && <span>在借 {state.count} 册</span>}
                    {state.pending > 0 && <Badge tone="blue">{state.count ? '待审核' : '全部待审核'} {state.pending} 册</Badge>}
                    {state.rejected && <Badge tone="red">审核未通过</Badge>}
                </div>
            </div>
            <LoanTerm row={row} />
            <div className="ledger-actions">
                <Details row={row} />
                {children}
            </div>
        </article>
    );
}

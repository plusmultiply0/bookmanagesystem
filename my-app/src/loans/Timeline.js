import { RelatedLink } from './LedgerTools';
import { Link } from 'react-router-dom';
import { day } from './loanDates';
import { Cover, BookTitle, Details } from './LoanBook';
import { Badge } from './Summary';
import Pages from './Pages';
import './Timeline.css';

function months(rows) {
    const groups = new Map();
    for (const row of rows) {
        const date = day(row.borrowdate) == null ? [] : row.borrowdate.split('-');
        const group = date.length ? date[0] + ' 年 ' + Number(date[1]) + ' 月' : '日期未记录';
        if (!groups.has(group)) groups.set(group, []);
        groups.get(group).push(row);
    }
    return [...groups];
}

function Entry({ row, compact }) {
    const returned = Boolean(row.returndate);
    return (
        <article className="history-entry">
            {!compact && <Cover row={row} />}
            <div>
                <BookTitle row={row} />
                <div className="history-range">
                    <span>{row.borrowdate || '借出日期未知'} → {row.returndate || '至今'}</span>
                    {row.days != null && <span>{returned ? '借阅' : '已借'} {row.days} 天</span>}
                </div>
            </div>
            <Badge tone={returned ? 'gray' : 'green'}>{returned ? '已归还' : '尚未归还'}</Badge>
            <div className="ledger-actions">
                <Details row={row} />
                {returned && row.name && <Link className="preview-action"
                    to={'/home/bookList?q=' + encodeURIComponent(row.name)}>查看馆藏</Link>}
                {!returned && <RelatedLink row={row} className="preview-action" to="/home/borrowList">查看在借</RelatedLink>}
            </div>
        </article>
    );
}

export default function Timeline({ rows, compact, ledger }) {
    return (
        <Pages rows={rows} ledger={ledger}>
            {page => compact ? (
                <div className="history-compact">
                    {page.map(row => <Entry key={row.id} row={row} compact />)}
                </div>
            ) : months(page).map(([month, items]) => (
                <section className="history-month" key={month}>
                    <h2>{month}</h2>
                    {items.map(row => <Entry key={row.id} row={row} />)}
                </section>
            ))}
        </Pages>
    );
}

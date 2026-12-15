import { Link } from 'react-router-dom';
import { Cover, BookTitle } from './LoanBook';
import { Badge } from './Summary';
import './FeeCard.css';

export default function FeeCard({ row, children }) {
    const { days, paid, amount, count } = row.bill;
    const returned = Number(row.isreturnbook) === 1;
    return (
        <article className={'fee-card ' + (!paid ? 'fee-due' : returned ? 'fee-closed' : 'fee-open')}>
            <Cover row={row} />
            <div className="fee-copy">
                <BookTitle row={row} />
                <div className="loan-counts">
                    <Badge tone={paid ? 'green' : 'red'}>{paid ? '已缴纳' : '待缴纳'}</Badge>
                    <Badge tone={returned ? 'gray' : 'amber'}>{returned ? '已归还' : '尚未归还'}</Badge>
                </div>
            </div>
            <div className="fee-breakdown">
                <span>借出 {row.borrowdate || '未知'}</span>
                <span>应还 {row.shouldreturndate || '未知'}</span>
                <strong>超期 {days} 天</strong>
                <span>1 元 × {days} 天 × {count} 册</span>
            </div>
            <div className="fee-total">
                <span>{paid ? '计费参考' : '应缴罚金'}</span>
                <strong>¥{amount.toFixed(2)}</strong>
                <div className="ledger-actions">
                    {!returned && <Link to="/home/borrowList">查看借阅</Link>}
                    {children}
                </div>
            </div>
        </article>
    );
}

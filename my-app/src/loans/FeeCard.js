import { RelatedLink } from './LedgerTools';
import { localDate } from './loanDates';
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
                <details>
                    <summary>费用明细</summary>
                    <p>{returned ? '归还日期 ' + localDate(new Date(Number(row.returntimestamp))) : '尚未归还，按当前时间估算'}</p>
                    {row.policy === 'calendar30'
                        ? <p>自应还日次日起计费 {days} 天。{row.pending_on && '已于 ' + row.pending_on + ' 暂停计费。'}</p>
                        : <p>借阅时长取整 {days + 31} 天，扣除 31 天后计费 {days} 天。</p>}
                    <p>1 元 × {days} 天 × {count} 册 = ¥{amount.toFixed(2)}</p>
                    {paid && <p>系统只记录已缴状态，以上为计费参考。</p>}
                </details>
            </div>
            <div className="fee-total">
                <span>{paid ? '计费参考' : '应缴罚金'}</span>
                <strong>¥{amount.toFixed(2)}</strong>
                <div className="ledger-actions">
                    <RelatedLink row={row} to={returned ? '/home/borrowHistory' : '/home/borrowList'}>
                        {returned ? '查看历史' : '查看借阅'}
                    </RelatedLink>
                    {children}
                </div>
            </div>
        </article>
    );
}

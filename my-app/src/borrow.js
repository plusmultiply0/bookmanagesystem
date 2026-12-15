import BatchReturn from './loans/BatchReturn';
import DueGuide from './loans/DueGuide';
import { orderLoans } from './loans/loanOrder';
import LedgerTools, { useLedger, matches, Choice, Categories, Period, TargetNote } from './loans/LedgerTools';
import RecordState from './loans/RecordState';
import { CheckCircleOutlined, CalendarOutlined, ReadOutlined, ClockCircleOutlined, AuditOutlined, ExclamationCircleOutlined } from '@ant-design/icons';
import { getLoans, getHistory } from './api/profile';
import useReaderList from './member/useReaderList';
import { Summary, useClock } from './loans/Summary';
import { elapsed, day, localDate, loanStatus } from './loans/loanDates';
import Pages from './loans/Pages';
import { LoanBook } from './loans/LoanBook';
import Download from './loans/Download';
import HistoryCharts from './loans/HistoryCharts';
import Timeline from './loans/Timeline';
import { Link } from 'react-router-dom';
import ReturnAction from './loans/ReturnAction';
import { getReaderLoans } from './api/books';

const BorrowList = ({ username }) => {
    const source = useReaderList(getLoans, username);
    const fees = useReaderList(getReaderLoans, username);
    const ledger = useLedger(username, 'current');
    const filter = ledger.q.status;
    const now = useClock();
    const today = localDate(new Date(now));
    const records = (source.items || []).map(row => ({ ...row, state: loanStatus(row, today) }));
    const selected = matches(records, ledger.q).filter(row => filter === 'all' || (filter === 'pending'
        ? row.state.pending > 0 : filter === 'rejected' ? row.state.rejected
            : row.state.count > 0 && row.state.kind === filter));
    const { date, order } = ledger.q;
    const visible = orderLoans(date ? selected.filter(row => row.state.count && day(row.shouldreturndate) === day(date))
        : selected, order);
    const count = key => source.items && records.reduce((sum, { state }) =>
        sum + (key === 'pending' ? state.pending : key === 'all' || key === state.kind ? state.count : 0), 0);
    return (
        <>
            <Summary label="借阅概览" active={filter} onSelect={status => ledger.change({ status })} metrics={[
                ['all', '当前在借', ReadOutlined, count('all'), '册', 'green'],
                ['soon', '3 天内到期', ClockCircleOutlined, count('soon'), '册', 'amber'],
                ['pending', '归还待审核', AuditOutlined, count('pending'), '册', 'blue'],
                ['late', '已逾期', ExclamationCircleOutlined, count('late'), '册', 'red'],
            ]} />
            {source.items && <TargetNote ledger={ledger} rows={records} />}
            <DueGuide today={today} records={records} ledger={ledger} />
            {records.length > 0 && <LedgerTools ledger={ledger} fields>
                <Categories rows={records} ledger={ledger} />
                <Choice field="status" ledger={ledger} label="借阅状态" options={{
                    all: '全部状态', normal: '借期充足', soon: '3 天内到期', late: '已逾期',
                    pending: '归还待审', rejected: '未通过审核', unknown: '日期未知',
                }} />
                <Choice field="order" ledger={ledger} label="借阅排序" options={{
                    '': '默认排序', due: '应还日期从早到晚', remaining: '剩余天数最少优先',
                    newest: '最近借出', oldest: '最早借出',
                }} />
            </LedgerTools>}
            <BatchReturn key={ledger.criteria} rows={visible} username={username} source={source}>
                {({ checkbox, start }) => (
                    <RecordState source={source} page="loans" size={visible.length}
                        clear={ledger.filtered ? ledger.clear : null}>
                        <div className="ledger-heading">
                            <h2>借阅书目<small>{visible.length} 种</small></h2>
                            <div className="ledger-actions">{start}<Link to="/home/bookList">浏览馆藏 →</Link></div>
                        </div>
                        <Pages rows={visible} ledger={ledger}>
                            {rows => rows.map(row => (
                                <LoanBook key={row.id} row={row}>
                                    {checkbox(row) || <ReturnAction row={row} username={username} fees={fees} source={source} now={now} />}
                                </LoanBook>
                            ))}
                        </Pages>
                    </RecordState>
                )}
            </BatchReturn>
        </>
    );
};

const BorrowHistory = ({ username }) => {
    const source = useReaderList(getHistory, username);
    const ledger = useLedger(username, 'history');
    const now = useClock();
    const today = localDate(new Date(now));
    const rows = (source.items || []).map(row => ({
        ...row, days: elapsed(row.borrowdate, row.returndate || today),
    })).sort((a, b) => (day(b.borrowdate) ?? -Infinity) - (day(a.borrowdate) ?? -Infinity));
    const visible = matches(rows, ledger.q).filter(row => ledger.q.status === 'all'
        || Boolean(row.returndate) === (ledger.q.status === 'returned'));
    const compact = Boolean(ledger.q.compact);
    const completed = rows.filter(row => row.returndate);
    const valid = completed.filter(row => row.days != null);
    const average = valid.length
        ? Number((valid.reduce((sum, row) => sum + row.days, 0) / valid.length).toFixed(1)) : null;
    const thisYear = rows.filter(row => day(row.borrowdate) != null && row.borrowdate.slice(0, 4) === today.slice(0, 4));
    return (
        <>
            <Summary label="历史概览" metrics={[
                ['total', '累计借阅', ReadOutlined, source.items && rows.length, '次', 'green'],
                ['returned', '已归还记录', CheckCircleOutlined, source.items && completed.length, '条', 'blue'],
                ['year', '本年借阅', CalendarOutlined, source.items && thisYear.length, '次', 'amber'],
                ['average', '平均借阅时长', ClockCircleOutlined, average, '天', 'gray'],
            ]} />
            {source.items && <TargetNote ledger={ledger} rows={rows} />}
            {rows.length > 0 && <HistoryCharts rows={rows} ledger={ledger} />}
            {rows.length > 0 && <LedgerTools ledger={ledger}>
                <Period ledger={ledger} rows={rows} />
                <Categories ledger={ledger} rows={rows} />
                <Choice field="status" label="归还状态" ledger={ledger}
                    options={{ all: '全部状态', returned: '已归还', open: '未归还' }} />
            </LedgerTools>}
            <RecordState source={source} page="history" size={visible.length} clear={ledger.filtered ? ledger.clear : null}>
                <div className="ledger-heading">
                    <h2>阅读足迹<small>{visible.length} 条</small></h2>
                    <div className="ledger-actions">
                        <Download rows={visible} />
                        <div className="history-switch" role="group" aria-label="历史视图">
                            {['时间轴', '紧凑列表'].map((name, i) => (
                                <button type="button" key={name} aria-pressed={compact === Boolean(i)}
                                    onClick={() => ledger.change({ compact: Boolean(i) })}>{name}</button>
                            ))}
                        </div>
                    </div>
                </div>
                <Timeline compact={compact} ledger={ledger} rows={visible} />
            </RecordState>
        </>
    );
};

export { BorrowList, BorrowHistory };

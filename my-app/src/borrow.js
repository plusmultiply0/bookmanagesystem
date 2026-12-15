import RecordState from './loans/RecordState';
import { CheckCircleOutlined, CalendarOutlined, ReadOutlined, ClockCircleOutlined, AuditOutlined, ExclamationCircleOutlined } from '@ant-design/icons';
import { getLoans, getHistory } from './api/profile';
import useReaderList from './member/useReaderList';
import { Summary, useClock } from './loans/Summary';
import { elapsed, day, localDate, loanStatus } from './loans/loanDates';
import Pages from './loans/Pages';
import { LoanBook } from './loans/LoanBook';
import Timeline from './loans/Timeline';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import ReturnAction from './loans/ReturnAction';
import { getReaderLoans } from './api/books';

const BorrowList = ({ username }) => {
    const source = useReaderList(getLoans, username);
    const fees = useReaderList(getReaderLoans, username);
    const [filter, setFilter] = useState('all');
    const now = useClock();
    const today = localDate(new Date(now));
    const records = (source.items || []).map(row => ({ ...row, state: loanStatus(row, today) }));
    const visible = records.filter(row => filter === 'all' || (filter === 'pending'
        ? row.state.pending > 0 : row.state.count > 0 && row.state.kind === filter));
    const count = key => source.items && records.reduce((sum, { state }) =>
        sum + (key === 'pending' ? state.pending : key === 'all' || key === state.kind ? state.count : 0), 0);
    return (
        <>
            <Summary label="借阅概览" active={filter} onSelect={setFilter} metrics={[
                ['all', '当前在借', ReadOutlined, count('all'), '册', 'green'],
                ['soon', '3 天内到期', ClockCircleOutlined, count('soon'), '册', 'amber'],
                ['pending', '归还待审核', AuditOutlined, count('pending'), '册', 'blue'],
                ['late', '已逾期', ExclamationCircleOutlined, count('late'), '册', 'red'],
            ]} />
            <RecordState source={source} page="loans" size={visible.length}
                clear={filter !== 'all' ? () => setFilter('all') : null}>
                <div className="ledger-heading">
                    <h2>借阅书目<small>{visible.length} 种</small></h2>
                    <Link to="/home/bookList">浏览馆藏 →</Link>
                </div>
                <Pages key={filter} rows={visible}>
                    {rows => rows.map(row => (
                        <LoanBook key={row.id} row={row}>
                            <ReturnAction row={row} username={username} fees={fees} source={source} now={now} />
                        </LoanBook>
                    ))}
                </Pages>
            </RecordState>
        </>
    );
};

const BorrowHistory = ({ username }) => {
    const source = useReaderList(getHistory, username);
    const now = useClock();
    const today = localDate(new Date(now));
    const rows = (source.items || []).map(row => ({
        ...row, days: elapsed(row.borrowdate, row.returndate || today),
    })).sort((a, b) => (day(b.borrowdate) ?? -Infinity) - (day(a.borrowdate) ?? -Infinity));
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
            <RecordState source={source} page="history" size={rows.length}>
                <Timeline rows={rows} />
            </RecordState>
        </>
    );
};

export { BorrowList, BorrowHistory };

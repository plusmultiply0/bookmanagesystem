import { BookOutlined, HeartOutlined, HistoryOutlined, ClockCircleOutlined } from '@ant-design/icons';
import { Link } from 'react-router-dom';
import { getReaderCollections } from '../api/books';
import { getLoans, getHistory } from '../api/profile';
import useReaderList from '../member/useReaderList';
import './ReadingStats.css';

export function loanTotals(records, today = new Date()) {
    // 以本地日历日为准，避免将 YYYY-MM-DD 当作 UTC 午夜。
    const start = new Date(today.getFullYear(), today.getMonth(), today.getDate());
    const end = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 3);
    let current = 0;
    let due = 0;
    for (const record of records) {
        const count = Math.max(0, Number(record.borrownum) || 0);
        current += count;
        const [year, month, day] = String(record.shouldreturndate).split('-').map(Number);
        const date = new Date(year, month - 1, day);
        if (date >= start && date <= end) due += count;
    }
    return { current, due };
}

function Metric({ icon, label, unit, value, to, source, note }) {
    const contents = <>
        <span className="metric-icon" aria-hidden="true">{icon}</span>
        <span className="metric-copy">
            <span>{label}{note && <small>{note}</small>}</span>
            {source.failed ? <strong className="metric-retry">点击重试</strong>
                : value == null ? <span role="status" aria-label="加载中" className="metric-loading" />
                    : <span><strong>{value}</strong> {unit}</span>}
        </span>
    </>;
    return source.failed
        ? <button className="study-metric" onClick={source.retry}>{contents}</button>
        : <Link className="study-metric" to={'/home/' + to}>{contents}</Link>;
}

export default function ReadingStats({ username }) {
    const loans = useReaderList(getLoans, username);
    const history = useReaderList(getHistory, username);
    const saved = useReaderList(getReaderCollections, username);
    const totals = loans.items && loanTotals(loans.items);
    return (
        <section className="study-stats" aria-label="阅读概览">
            <Metric icon={<BookOutlined />} label="当前在借" value={totals?.current} unit="本"
                to="borrowList" source={loans} />
            <Metric icon={<HeartOutlined />} label="我的收藏" value={saved.items?.length} unit="本"
                to="collectList" source={saved} />
            <Metric icon={<HistoryOutlined />} label="累计借阅" value={history.items?.length} unit="次"
                to="borrowHistory" source={history} />
            <Metric icon={<ClockCircleOutlined />} label="即将到期" note="含今天至三天后" value={totals?.due}
                unit="本" to="borrowList" source={loans} />
        </section>
    );
}

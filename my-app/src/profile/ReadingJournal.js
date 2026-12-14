import { useMemo, useState } from 'react';
import { BarChartOutlined } from '@ant-design/icons';
import { Link } from 'react-router-dom';
import SectionState from './SectionState';
import './ReadingJournal.css';

// 用本地日历解析借阅日期，拒绝自动进位的 2 月 30 日等无效日期。
export function groupHistory(items) {
    const years = new Map();
    for (const row of items || []) {
        const match = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(row.borrowdate);
        if (!match) continue;
        const [, year, month, day] = match.map(Number);
        const date = new Date(year, month - 1, day);
        if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) continue;
        if (!years.has(year)) years.set(year, Array.from({ length: 12 }, () => []));
        years.get(year)[month - 1].push({ day, name: row.name });
    }
    for (const months of years.values()) {
        for (const rows of months) rows.sort((a, b) => a.day - b.day);
    }
    return years;
}

function Trend({ months, month, select }) {
    const counts = months.map(rows => rows.length);
    const max = Math.max(...counts);
    return (
        <section className="journal-trend" aria-label="月度借阅趋势">
            <h3>借阅趋势<small>全年共 {counts.reduce((a, b) => a + b, 0)} 次</small></h3>
            <div className="journal-bars">
                {counts.map((count, i) => (
                    <button key={i} aria-pressed={i === month} onClick={() => select(i)}
                        aria-label={`${i + 1} 月借阅 ${count} 次`}>
                        <span>{count || ''}</span>
                        <i style={{ height: count ? Math.max(3, 100 * count / max) + '%' : '2px' }} />
                        <span>{i + 1}月</span>
                    </button>
                ))}
            </div>
            <p className="journal-caption">{month + 1} 月借阅 {counts[month]} 次</p>
        </section>
    );
}

function YearView({ year, months }) {
    const [month, select] = useState(() => 11 - [...months].reverse().findIndex(rows => rows.length));
    return (
        <div className="journal-body">
            <Trend months={months} month={month} select={select} />
        </div>
    );
}

export default function ReadingJournal({ history }) {
    const grouped = useMemo(() => groupHistory(history.items), [history.items]);
    const years = [...grouped.keys()].sort((a, b) => b - a);
    const [choice, setChoice] = useState(null);
    const year = grouped.has(choice) ? choice : years[0];
    return (
        <section className="study-panel reading-journal" aria-labelledby="journal-title">
            <header>
                <h2 id="journal-title"><BarChartOutlined aria-hidden="true" />阅读足迹</h2>
                {year && <select aria-label="借阅年份" value={year} onChange={event => setChoice(Number(event.target.value))}>
                    {years.map(y => <option key={y} value={y}>{y} 年</option>)}
                </select>}
            </header>
            {!history.items ? <SectionState title="借阅历史" failed={history.failed} retry={history.retry} /> :
                year ? <YearView key={year} year={year} months={grouped.get(year)} /> :
                    <p className="study-empty">还没有可统计的借阅日期。<Link to="/home/bookList">浏览馆藏 →</Link></p>}
        </section>
    );
}

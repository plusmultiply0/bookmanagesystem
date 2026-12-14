import { useMemo, useState } from 'react';
import { BarChartOutlined } from '@ant-design/icons';
import { Link } from 'react-router-dom';
import SectionState from './SectionState';
import YearReport from './YearReport';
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
                        <span>{i + 1}<em>月</em></span>
                    </button>
                ))}
            </div>
            <p className="journal-caption">选择月份查看借阅日历。</p>
        </section>
    );
}

function Calendar({ year, month, records, selected, onSelect }) {
    const start = (new Date(year, month, 1).getDay() + 6) % 7;
    const length = new Date(year, month + 1, 0).getDate();
    const days = Array(length).fill(0);
    for (const row of records) days[row.day - 1]++;
    return (
        <section className="journal-calendar" aria-label="借阅日历">
            <h3>{month + 1} 月借阅日历<small>点选日期查看书目</small></h3>
            <div className="journal-dates">
                {Array.from('一二三四五六日', day => <span key={day}>{day}</span>)}
                {days.map((count, index) => (
                    <button key={index} disabled={!count} aria-pressed={selected === index + 1}
                        style={index === 0 ? { gridColumnStart: start + 1 } : undefined}
                        aria-label={`${month + 1} 月 ${index + 1} 日借阅 ${count} 次`}
                        onClick={() => onSelect(selected === index + 1 ? null : index + 1)}>
                        {index + 1}
                    </button>
                ))}
            </div>
        </section>
    );
}

function YearView({ year, months }) {
    const [month, select] = useState(() => 11 - [...months].reverse().findIndex(rows => rows.length));
    const [day, setDay] = useState(null);
    const [expanded, setExpanded] = useState(false);
    function chooseDay(value) {
        setDay(value);
        setExpanded(false);
    }
    const visible = day ? months[month].filter(item => item.day === day) : months[month];
    return (
        <div className="journal-body">
            <Trend months={months} month={month} select={value => { select(value); chooseDay(null); }} />
            <Calendar year={year} month={month} records={months[month]} selected={day} onSelect={chooseDay} />
            <div className="journal-list" aria-live="polite">
                <strong>{month + 1} 月{day && ` ${day} 日`} · {visible.length} 次借阅</strong>
                {day && <button className="study-link" onClick={() => chooseDay(null)}>查看整月</button>}
                {visible.length > 0 ? <ul>{(expanded ? visible : visible.slice(0, 4)).map((item, index) => (
                    <li key={index}><time dateTime={[year, month + 1, item.day].map(v => String(v).padStart(2, '0')).join('-')}>{item.day} 日</time>{item.name || '书名未记录'}</li>
                ))}</ul> : <p>本月暂无借阅记录</p>}
                {visible.length > 4 && <button className="study-link journal-more" aria-expanded={expanded}
                    onClick={() => setExpanded(!expanded)}>
                    {expanded ? '收起书目' : `查看全部 ${visible.length} 条`}
                </button>}
            </div>
        </div>
    );
}

export default function ReadingJournal({ history, saved }) {
    const grouped = useMemo(() => groupHistory(history.items), [history.items]);
    const savedYears = (saved.items || []).flatMap(({ savedOn }) =>
        /^\d{4}-\d{2}-\d{2}$/.test(savedOn) ? [Number(savedOn.slice(0, 4))] : []);
    const years = [...new Set([...grouped.keys(), ...savedYears])].sort((a, b) => b - a);
    const [choice, setChoice] = useState(null);
    const year = years.includes(choice) ? choice : years[0];
    return (
        <section className="study-panel reading-journal" aria-labelledby="journal-title">
            <header>
                <h2 id="journal-title"><BarChartOutlined aria-hidden="true" />阅读足迹</h2>
                {year && <div className="report-controls">
                    <select aria-label="统计年份" value={year} onChange={event => setChoice(Number(event.target.value))}>
                        {years.map(y => <option key={y} value={y}>{y} 年</option>)}
                    </select>
                    {history.items && saved.items && <YearReport year={year} saved={saved.items}
                        months={grouped.get(year) || Array.from({ length: 12 }, () => [])} />}
                    {saved.failed && <button className="study-link" onClick={saved.retry}>重试加载收藏</button>}
                </div>}
            </header>
            {!history.items ? <SectionState title="借阅历史" failed={history.failed} retry={history.retry} /> :
                grouped.has(year) ? <YearView key={year} year={year} months={grouped.get(year)} /> :
                    <p className="study-empty">还没有可统计的借阅日期。<Link to="/home/bookList">浏览馆藏 →</Link></p>}
        </section>
    );
}

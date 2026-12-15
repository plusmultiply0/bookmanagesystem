import { useState } from 'react';
import { day, localDate } from './loanDates';
import { BellOutlined, CalendarOutlined, LeftOutlined, RightOutlined } from '@ant-design/icons';
import './DueGuide.css';

export default function DueGuide({ records, ledger, today }) {
    const active = records.filter(row => row.state.count && row.state.left != null);
    const urgent = active.filter(row => row.state.left >= 0 && row.state.left <= 3)
        .sort((a, b) => a.state.left - b.state.left);
    const first = urgent[0];
    if (!active.length && !ledger.q.date) return null;
    const copies = urgent.reduce((n, row) => n + row.state.count, 0);
    return (
        <section className="due-guide" aria-label="近期应还">
            {first && <div className="due-note">
                <BellOutlined aria-hidden="true" />
                <span>《{first.name}》{first.state.left ? first.state.left + ' 天后到期' : '今天应还'}，<span className="due-total">3 天内应还 {copies} 册</span></span>
                <button type="button" onClick={() => ledger.show({ status: 'soon', order: 'due' })}>查看临期 →</button>
            </div>}
            <details className="due-calendar" open={Boolean(ledger.q.date)}>
                <summary><CalendarOutlined /> 应还日历{ledger.q.date && ' · ' + ledger.q.date}</summary>
                <Month records={active} today={today} ledger={ledger} />
            </details>
        </section>
    );
}

function Month({ records, today, ledger }) {
    const { q, show } = ledger;
    const [month, setMonth] = useState(() => {
        const [year, m] = (q.date || today).split('-').map(Number);
        return new Date(year, m - 1, 1);
    });
    const year = month.getFullYear(), m = month.getMonth();
    const totals = new Map();
    for (const row of records) {
        const key = day(row.shouldreturndate);
        totals.set(key, (totals.get(key) || 0) + row.state.count);
    }
    return (
        <div className="due-month">
            <div className="due-nav">
                <button type="button" aria-label="上个月" onClick={() => setMonth(new Date(year, m - 1, 1))}><LeftOutlined /></button>
                <strong>{year} 年 {m + 1} 月</strong>
                <button type="button" aria-label="下个月" onClick={() => setMonth(new Date(year, m + 1, 1))}><RightOutlined /></button>
            </div>
            <div className="due-grid">
                {[...'一二三四五六日'].map(d => <span key={d}>{d}</span>)}
                {Array.from({ length: new Date(year, m + 1, 0).getDate() }, (_, i) => {
                    const date = localDate(new Date(year, m, i + 1));
                    const n = totals.get(day(date));
                    return <button type="button" key={date} disabled={!n} aria-pressed={date === q.date}
                        aria-current={date === today ? 'date' : undefined} aria-label={date + ' 应还 ' + (n || 0) + ' 册'}
                        style={!i ? { gridColumnStart: (month.getDay() + 6) % 7 + 1 } : undefined}
                        onClick={() => show({ date: q.date === date ? '' : date })}>
                        {i + 1}{n && <small>{n}册</small>}
                    </button>;
                })}
            </div>
            <p>选择有标记的日期查看当日应还书目，已提交审核的册数不计入日历。</p>
        </div>
    );
}

import { day } from './loanDates';
import './HistoryCharts.css';

export function monthlyCounts(rows, year) {
    const counts = Array(12).fill(0);
    for (const { borrowdate: date } of rows) {
        if (day(date) != null && date.startsWith(year + '-')) counts[Number(date.split('-')[1]) - 1]++;
    }
    return counts;
}

export default function HistoryCharts({ rows, ledger }) {
    const { q, change } = ledger;
    const first = rows.find(row => day(row.borrowdate) != null);
    const year = q.year || first?.borrowdate.slice(0, 4);
    const counts = monthlyCounts(rows, year);
    const peak = Math.max(1, ...counts);
    return (
        <div className="history-charts">
            <section aria-label="月度借阅趋势" className="history-plot">
                <header><h2>月度借阅趋势</h2><span>{year ? year + ' 年 · 全年 ' + counts.reduce((n, c) => n + c) + ' 次' : '日期未记录'}</span></header>
                <div className="month-bars">
                    {counts.map((count, i) => {
                        const month = String(i + 1);
                        const active = q.month === month && q.year === year;
                        const label = year + ' 年 ' + month + ' 月借阅 ' + count + ' 次';
                        return <button type="button" key={month} disabled={!count} title={label}
                            aria-label={label} aria-pressed={active}
                            onClick={() => change({ year, month: active ? '' : month })}>
                            <span>{count || ''}</span>
                            <i style={{ height: count ? Math.max(5, count / peak * 78) : 2 }} />
                            <small>{i + 1}月</small>
                        </button>;
                    })}
                </div>
            </section>
        </div>
    );
}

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
            <CategoriesChart rows={rows} ledger={ledger} />
        </div>
    );
}

const palette = ['#246651', '#c38d45', '#6a92a1', '#a65d46', '#9eae8a'];

export function distribution(rows) {
    const totals = new Map();
    for (const row of rows) {
        const type = row.book?.type?.trim() || '';
        totals.set(type, (totals.get(type) || 0) + 1);
    }
    const sorted = [...totals].sort((a, b) => b[1] - a[1]);
    if (sorted.length > 5) sorted.splice(4, Infinity, [null, sorted.slice(4).reduce((n, [, count]) => n + count, 0)]);
    return sorted;
}

function CategoriesChart({ rows, ledger }) {
    const parts = distribution(rows);
    let offset = 0;
    const stops = parts.map(([, count], i) => {
        const from = offset;
        offset += 100 * count / rows.length;
        return palette[i] + ' ' + from + '% ' + offset + '%';
    });
    return (
        <section className="history-plot" aria-label="阅读分类分布">
            <header><h2>阅读分类分布</h2><span>全部借阅记录</span></header>
            <div className="history-mix">
                <div className="mix-ring" aria-hidden="true" style={{ background: 'conic-gradient(' + stops.join(',') + ')' }}>
                    <strong>{rows.length}<small>次借阅</small></strong>
                </div>
                <div className="mix-legend">
                    {parts.map(([type, count], i) => {
                        const title = type === null ? '其余分类' : type || '分类未记录';
                        return <button type="button" key={i} disabled={!type} title={title + ' · ' + count + ' 次'}
                            aria-pressed={Boolean(type) && ledger.q.category === type}
                            onClick={() => ledger.change({ category: ledger.q.category === type ? '' : type })}>
                            <i style={{ background: palette[i] }} /><span>{title}</span>
                            <b>{Math.round(count * 100 / rows.length)}%</b>
                        </button>;
                    })}
                </div>
            </div>
        </section>
    );
}

import { useState } from 'react';
import { Link } from 'react-router-dom';
import { TeamOutlined, BookOutlined, ReadOutlined, StarOutlined, RightOutlined } from '@ant-design/icons';
import { Cover, number, Tabs, useAdminData } from './query';

function Trend({ trend, today }) {
    const [range, setRange] = useState('12');
    const [selected, setSelected] = useState(null);
    const last = Object.keys(trend).sort().pop() || today.slice(0, 7);
    const [year, month] = last.split('-').map(Number);
    const points = Array.from({ length: Number(range) }, (_, i) => {
        const key = new Date(Date.UTC(year, month - Number(range) + i, 1)).toISOString().slice(0, 7);
        return { key, borrow: 0, returned: 0, ...trend[key] };
    });
    const ceiling = Math.max(4, Math.ceil(Math.max(...points.flatMap(p => [p.borrow, p.returned])) / 4) * 4);
    const x = i => i * 100 / (points.length - 1);
    const y = v => 100 - v * 100 / ceiling;
    const path = key => points.map((p, i) => [x(i), y(p[key])].join(',')).join(' ');
    const current = points[selected ?? points.length - 1];
    return <section className="adm-panel adm-chart">
        <div className="adm-heading">
            <h2>借还趋势</h2>
            <Tabs name="趋势时段" value={range} options={{ 6: '6 个月', 12: '12 个月' }}
                onChange={r => { setRange(r); setSelected(null); }} />
        </div>
        <div className="adm-legend">
            <span>{points[0].key} 至 {last}</span>
            <span><i />借出 <b>{current.borrow}</b></span>
            <span><i />归还 <b>{current.returned}</b></span>
            <b>{current.key}</b>
        </div>
        <div className="adm-plot" onMouseLeave={() => setSelected(null)}>
            {[0, 1, 2, 3, 4].map(n => <div key={n} style={{ top: n * 25 + '%' }} className="adm-rule">
                <span>{ceiling * (4 - n) / 4}</span></div>)}
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                <defs><linearGradient id="adm-ink" x1="0" y1="0" x2="0" y2="1">
                    <stop stopColor="#2c846c" stopOpacity=".22" /><stop offset="1" stopColor="#2c846c" stopOpacity=".02" />
                </linearGradient></defs>
                <polygon points={'0,100 ' + path('borrow') + ' 100,100'} fill="url(#adm-ink)" />
                {['borrow', 'returned'].map((key, i) => <polyline key={key} points={path(key)}
                    stroke={i ? '#c58b38' : '#176850'} fill="none" vectorEffect="non-scaling-stroke"
                    strokeWidth="2.3" strokeLinejoin="round" />)}
            </svg>
            {points.map((p, i) => <button key={p.key} aria-label={p.key + ' 借出 ' + p.borrow + ' 归还 ' + p.returned}
                style={{ left: x(i) + '%', width: 100 / (points.length - 1) + '%' }}
                onFocus={() => setSelected(i)} onClick={() => setSelected(i)} onMouseEnter={() => setSelected(i)}
                className={current === p ? 'highlight' : ''}>
                <i style={{ top: y(p.borrow) + '%' }} /><i style={{ top: y(p.returned) + '%' }} />
                <span>{p.key.slice(5)}月</span>
            </button>)}
        </div>
    </section>;
}

function Activity({ data }) {
    const slices = [
        ['month', '近 30 天', '#17624e'], ['quarter', '31 至 90 天', '#85ad97'],
        ['older', '90 天以前', '#d8a255'], ['never', '从未借阅', '#dfdfd4'],
    ];
    let end = 0;
    const bands = slices.map(([key, , color]) => {
        const from = end;
        end += (data.counts[key] || 0) / (data.readers || 1) * 100;
        return color + ' ' + from + '% ' + end + '%';
    });
    return <section className="adm-panel adm-activity">
        <div className="adm-heading"><h2>读者活跃度</h2><small>按最近借阅时间</small></div>
        <div className="adm-act-body">
            <div className="adm-donut" style={{ background: data.readers ? 'conic-gradient(' + bands.join(',') + ')' : '#efeee7' }}>
                <div><b>{number(data.counts.month)}</b><small>近 30 天借阅</small></div>
            </div>
            <div className="adm-keys">{slices.map(([key, label, color]) => <div key={key}>
                <i style={{ background: color }} />{label}<b>{number(data.counts[key])}</b>
            </div>)}</div>
        </div>
        <small>截至 {data.asOf}，按读者人数统计</small>
    </section>;
}

function Popular({ data, link }) {
    const [key, setKey] = useState('hotLoans');
    const rows = data[key];
    const [more, expand] = useState(false);
    return <section className="adm-panel">
        <div className="adm-heading"><h2>热门图书</h2>
            <Tabs name="榜单" value={key} options={{ hotLoans: '借阅榜', hotSaved: '收藏榜' }} onChange={setKey} />
        </div>
        {rows.length ? rows.slice(0, more ? 10 : 5).map((r, i) =>
            <Link key={r.book_id ?? r.isbn} className="adm-rank" title={r.name + ' · ISBN ' + r.isbn}
                to={link + '&tab=' + (key === 'hotLoans' ? 'loans' : 'saved') +
                    (r.book_id ? '&book_id=' + r.book_id : '&isbn=' + encodeURIComponent(r.isbn))}>
                <em>{String(i + 1).padStart(2, '0')}</em>
                <Cover book={r} />
                <span><strong>{r.name}</strong><small>{rows.some(other => other !== r && other.name === r.name)
                    ? 'ISBN ' + r.isbn : r.author}</small></span>
                <span className="adm-meter"><i style={{ width: r.count / rows[0].count * 100 + '%' }} /></span>
                <b>{number(r.count)} <small>{key === 'hotLoans' ? '次' : '条'}</small></b>
            </Link>) : <p className="adm-empty">暂无排行记录</p>}
        {rows.length > 5 && <button className="adm-text adm-more" onClick={() => expand(!more)}>{more ? '收起' : '查看前十名'}</button>}
    </section>;
}

export default function Overview({ source, revision }) {
    const { data, fallback } = useAdminData('overview', { source }, revision);
    if (fallback) return fallback;
    const d = data;
    const link = '/home/readerManage?source=' + source;
    const cards = [
        ['读者总数', d.readers, TeamOutlined, '近 30 天借阅 ' + number(d.counts.month) + ' 人', link],
        ['馆藏种类', d.books, BookOutlined, '可借 ' + number(d.available) + ' 册', '/home/bookManage?source=' + source],
        ['累计借阅', d.borrowed, ReadOutlined, '已借出未归还 ' + number(d.counts.active) + ' 册', link + '&tab=loans'],
        ['当前收藏', d.collected, StarOutlined, '有效收藏记录', link + '&tab=saved'],
    ];
    return <>
        <div className="adm-totals">
            {cards.map(([label, count, Icon, note, to]) => {
                const content = <><span><Icon />{label}</span><strong>{number(count)}</strong><small>{note}</small></>;
                return to ? <Link key={label} to={to}>{content}</Link> : <div key={label}>{content}</div>;
            })}
        </div>
        <div className="adm-grid">
            <Trend trend={d.trend} today={d.asOf} />
            <Activity data={d} />
            <Popular data={d} link={link} />
            <section className="adm-panel adm-lending">
                <div className="adm-heading"><h2>借阅状态</h2><small>截至 {d.asOf}</small></div>
                {[['active', '未归还', '册'], ['pending', '归还待审批', '笔'], ['overdue', '逾期未还', '笔']].map(([k, label, unit]) =>
                    <Link key={k} to={link + '&status=' + k}>{label}<b>{number(d.counts[k])} <small>{unit}</small></b><RightOutlined /></Link>)}
                <p>未归还册数包含已申请归还、等待审批的图书。</p>
                <h2>{d.groups ? '模拟读者分组' : '读者性别分布'}</h2>
                <div className="adm-gender">{Object.entries(d.groups || d.gender).map(([k, v]) => <span key={k}>{k} <b>{v}</b></span>)}</div>
            </section>
        </div>
    </>;
}

import { useState } from 'react';
import { Modal, message } from 'antd';
import {
    BookOutlined, ReadOutlined, AuditOutlined, ClockCircleOutlined, CalendarOutlined, WarningOutlined,
    SearchOutlined, SettingOutlined, LeftOutlined, RightOutlined, DownloadOutlined, BellOutlined, InboxOutlined,
} from '@ant-design/icons';
import { memberApi } from '../api/session';
import { Cover, Tabs, number, useAdminData } from './query';
import { saveRows } from './bookFiles';

function Metrics({ rows }) {
    return <div className="adm-totals catalog-totals">
        {rows.map(([Icon, title, amount, hint, action]) => {
            const Tag = action ? 'button' : 'div';
            return <Tag key={title} onClick={action}><span><Icon />{title}</span>
                <strong>{number(amount)}</strong><small>{hint}</small></Tag>;
        })}
    </div>;
}

function Search({ placeholder, value, search }) {
    return <form key={value} onSubmit={e => { e.preventDefault(); search(e.currentTarget.elements.query.value.trim()); }}>
        <SearchOutlined /><input type="search" name="query" aria-label={placeholder} defaultValue={value} maxLength={100} placeholder={placeholder} />
        <button>搜索</button>
    </form>;
}

export function Grid({ data, headers, go, children }) {
    if (!data.items.length) return <p className="adm-empty">暂无符合条件的记录</p>;
    return <>
        <div className="adm-scroll"><table><thead><tr>{headers.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
            <tbody>{children}</tbody></table></div>
        <div className="adm-pager"><span>共 {number(data.total)} 条</span>
            <button aria-label="上一页" disabled={data.page === 1} onClick={() => go(data.page - 1)}><LeftOutlined /></button>
            <select aria-label="页码" value={data.page} onChange={e => go(Number(e.target.value))}>
                {Array.from({ length: data.pages }, (_, i) => <option value={i+1} key={i}>{i+1} / {data.pages}</option>)}
            </select>
            <button aria-label="下一页" disabled={data.page === data.pages} onClick={() => go(data.page + 1)}><RightOutlined /></button>
        </div>
    </>;
}

function Action({ title, label, path, body, close, done, disabled, children }) {
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    async function submit() {
        if (busy) return;
        setBusy(true);
        try {
            const { data } = await memberApi.post('/api/admin/' + path, { source: 'live', ...body });
            message.success(data.msg);
            done();
        } catch (err) {
            setError(err.response?.data?.msg || '未能确认结果，请刷新后核对');
            setBusy(false);
        }
    }
    return <Modal open title={title} okText={label} okButtonProps={{ disabled }} cancelText="取消"
        onOk={submit} onCancel={() => !busy && close()} confirmLoading={busy}>
        <div className="catalog-form ops-dialog">{children}</div>
        {error && <p className="catalog-error" role="alert">{error}</p>}
    </Modal>;
}

function Adjust({ row, ...props }) {
    const [reason, choose] = useState('采购入库');
    const [note, setNote] = useState('');
    const [amount, change] = useState('1');
    const delta = ['报损', '遗失'].includes(reason) ? -Number(amount) : Number(amount);
    const current = row.number + delta;
    const invalid = !Number.isInteger(delta) || !delta || current < 0 || current > 999999999 ||
        (reason !== '盘点纠正' && Number(amount) < 1);
    return <Action {...props} title="调整库存" path="stock-adjust" label="确认调整" disabled={invalid}
        body={{ book_id: row.book_id, isbn: row.isbn, expected: row.number, delta, note, reason }}>
        <b>《{row.name}》</b><small>ISBN {row.isbn} · 在借 {row.borrowed} 册 · 归还待审 {row.pending} 册</small>
        <div className="catalog-fields">
            <label>调整原因<select value={reason} onChange={e => { choose(e.target.value); change('1'); }}>
                {['采购入库', '报损', '遗失', '盘点纠正'].map(r => <option key={r}>{r}</option>)}</select></label>
            <label>{reason === '盘点纠正' ? '调整量（可填负数）' : reason === '采购入库' ? '入库册数' : '扣减册数'}
                <input type="number" value={amount} onChange={e => change(e.target.value)} /></label>
        </div>
        <label>备注<textarea rows={2} maxLength={240} value={note} onChange={e => setNote(e.target.value)} /></label>
        <p className="ops-summary">{invalid ? '请核对调整册数，可借库存不得为负' :
            '可借库存　' + row.number + ' → ' + current + ' 册　　实有 ' + (row.total + delta) + ' 册'}</p>
    </Action>;
}

function Policy({ threshold, ...props }) {
    const [value, change] = useState(threshold);
    return <Action {...props} title="设置库存预警线" label="保存" path="stock-policy"
        disabled={value < 2 || value > 999 || !Number.isInteger(value)} body={{ threshold: value, expected: threshold }}>
        <label>可借不足多少册时提示库存偏低？
            <input type="number" value={value || ''} min="2" max="999" onChange={e => change(Number(e.target.value))} /></label>
        <small>可设置 2–999 册。日常馆藏统一使用此预警线，零库存单独标记。</small>
    </Action>;
}

const levels = { '': '全部库存', scarce: '库存不足', low: '偏低', empty: '缺货', normal: '正常' };
const stamp = value => value.replace('T', ' ').slice(0, 16);

function useList(path, source, revision) {
    const [query, set] = useState({ page: 1, q: '' });
    const [modal, open] = useState(null);
    const [changes, refresh] = useState(0);
    const update = params => set({ ...query, page: 1, ...params });
    const result = useAdminData(path, { source, ...query }, revision + '-' + changes);
    const close = () => open(null);
    const done = () => { close(); refresh(n => n+1); };
    return { ...result, query, update, modal, open, close, done, go: page => update({ page }) };
}

export function Stock({ source, revision }) {
    const live = source === 'live';
    const [tab, switchTo] = useState('stock');
    const history = tab === 'stock-changes';
    const { data, fallback, query, update, modal, open, close, done, go } = useList(tab, source, revision);
    const s = data?.stats;
    return <>
        {s && <Metrics rows={[
            [BookOutlined, '实有馆藏', s.total, '册 · 含在借与归还待审'],
            [InboxOutlined, '可借库存', s.available, '册 · 可立即借阅'],
            [ReadOutlined, '在借', s.borrowed, '册 · 未申请归还'],
            [AuditOutlined, '归还待审', s.pending, '册 · 审核后入库'],
        ]} />}
        <section className="adm-panel adm-readers ops-panel">
            <div className="adm-heading">
                {live ? <Tabs options={{ stock: '库存预警', 'stock-changes': '调整记录' }} name="库存视图" value={tab}
                    onChange={t => { switchTo(t); update({ q: '', level: '' }); }} /> : <h2>库存预警</h2>}
                {live && s && <button className="adm-text" onClick={() => open({ threshold: s.threshold })}><SettingOutlined /> 设置预警线</button>}
            </div>
            {s && <div className="ops-alert">
                <WarningOutlined /> 可借不足 {s.threshold} 册
                <button onClick={() => update({ level: 'low', q: '' })}>偏低 <b>{s.low}</b> 种</button>
                <button onClick={() => update({ level: 'empty', q: '' })}>缺货 <b>{s.empty}</b> 种</button>
                {!!s.unmatched && <span>另有 {s.unmatched} 册未关联馆藏，未计入总数</span>}
            </div>}
            <div className="adm-search">
                <Search value={query.q} search={q => update({ q })} placeholder={history ? '书名、ISBN 或操作人' : '书名、ISBN、作者或分类'} />
                {!history && <select aria-label="库存状态" value={query.level || ''} onChange={e => update({ level: e.target.value })}>
                    {Object.entries(levels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select>}
                {(query.q || query.level) && <button className="adm-text" onClick={() => update({ q: '', level: '' })}>重置</button>}
            </div>
            {fallback || (history ?
                <Grid data={data} go={go} headers={['操作时间', '图书 / ISBN', '原因', '调整量', '可借库存', '操作人', '备注']}>
                    {data.items.map(r => <tr key={r.id}><td>{stamp(r.created_at)}</td><td>{r.name}<small>{r.isbn}</small></td>
                        <td>{r.reason}</td><td>{r.current > r.previous ? '+' : ''}{r.current-r.previous}</td>
                        <td>{r.previous} → {r.current}</td><td>{r.operator}</td><td className="ops-note">{r.note || '—'}</td></tr>)}
                </Grid> :
                <Grid data={data} go={go} headers={['图书 / ISBN', '实有', '可借', '在借', '待审', '状态', ...(live ? ['操作'] : [])]}>
                    {data.items.map(r => <tr key={r.book_id}>
                        <td><div className="adm-book"><Cover book={r} /><span><strong title={r.name}>{r.name}</strong><small>{r.isbn}</small></span></div></td>
                        <td>{r.total}</td><td><b>{r.number}</b></td><td>{r.borrowed}</td><td>{r.pending}</td>
                        <td><span className={'catalog-state ' + r.level}>{levels[r.level]}</span></td>
                        {live && <td><button className="adm-text" onClick={() => open({ row: r })}>调整库存</button></td>}</tr>)}
                </Grid>)}
        </section>
        {modal?.row && <Adjust {...modal} done={done} close={close} />}
        {modal?.threshold && <Policy {...modal} done={done} close={close} />}
    </>;
}

const groups = { overdue: '全部逾期', week: '逾期 1–7 天', month: '逾期 8–30 天', long: '逾期超过 30 天', soon: '3 天内到期' };
const loanColumns = { username: '读者', name: '图书', isbn: 'ISBN', loan_id: '借阅编号', start: '借出日期',
    due: '应还日期', days: '逾期天数', copies: '册数', count: '催还次数', last: '最近提醒' };

function Remind({ rows, ...props }) {
    return <Action {...props} title="确认发送站内提醒？" label="确认发送" path="remind"
        body={{ loans: rows.map(({ loan_id, version }) => ({ loan_id, version })) }}>
        <p>将向 {new Set(rows.map(r => r.username)).size} 位读者发送 {rows.length} 条站内通知。每笔借阅每天最多提醒一次。</p>
        <div className="ops-summary">{rows.map(r => <div key={r.id}>{r.username}　《{r.name}》 · 逾期 {r.days} 天</div>)}</div>
        <small>提醒包含图书、应还日期和逾期天数。若有借阅状态变化，本批取消发送。</small>
    </Action>;
}

export function Overdue({ source, revision }) {
    const live = source === 'live';
    const [tab, switchTo] = useState('overdue');
    const history = tab === 'reminders';
    const { data, fallback, query, update, modal, open, close, done, go } = useList(tab, source, revision);
    const [ids, select] = useState([]);
    const reset = params => { select([]); update(params); };
    const group = query.group || 'overdue';
    const show = group => reset({ group, q: '' });
    const s = data?.stats;
    const allow = live && !history && group !== 'soon';
    const enabled = allow && data ? data.items.filter(r => !r.blocked) : [];
    const checked = enabled.filter(r => ids.includes(r.loan_id));
    const pick = <input type="checkbox" aria-label="选择本页可催还借阅" disabled={!enabled.length}
        checked={enabled.length > 0 && enabled.length === checked.length} onChange={e => select(e.target.checked ? enabled.map(r => r.loan_id) : [])} />;
    async function download() {
        try {
            const { data } = await memberApi.get('/api/admin/overdue?' + new URLSearchParams({ ...query, source, export: 1 }));
            await saveRows(data.items, loanColumns, groups[group] + '-' + data.stats.asOf);
        } catch { message.error('导出失败，请重试'); }
    }
    return <>
        {s && <Metrics rows={[
            [CalendarOutlined, '即将到期', s.soon, '今天至未来 3 天', () => show('soon')],
            [ClockCircleOutlined, '逾期 1–7 天', s.week, '笔 · 短期逾期', () => show('week')],
            [ClockCircleOutlined, '逾期 8–30 天', s.month, '笔 · 需跟进', () => show('month')],
            [WarningOutlined, '超过 30 天', s.long, '笔 · 长期逾期', () => show('long')],
        ]} />}
        <section className="adm-panel adm-readers ops-panel">
            <div className="adm-heading">
                {live ? <Tabs options={{ overdue: '到期与逾期', reminders: '催还记录' }} value={tab} name="逾期视图"
                    onChange={t => { switchTo(t); reset({ q: '', group: 'overdue' }); }} /> : <h2>到期与逾期</h2>}
                {s && <small>截至 {s.asOf} · 共 {s.overdue} 笔逾期，已排除归还待审</small>}
            </div>
            <div className="adm-search">
                <Search value={query.q} search={q => reset({ q })} placeholder="读者、书名、ISBN 或借阅编号" />
                {!history && <>
                    <select value={group} aria-label="逾期时长" onChange={e => reset({ group: e.target.value })}>
                        {Object.entries(groups).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select>
                    <select value={query.sort || 'desc'} aria-label="天数排序" onChange={e => reset({ sort: e.target.value })}>
                        <option value="desc">最早到期优先</option><option value="asc">最晚到期优先</option></select>
                    {live && <button className="adm-text" disabled={!data?.total} onClick={download}><DownloadOutlined /> 导出</button>}
                    {allow && <button className="catalog-primary" disabled={!checked.length} onClick={() => open(checked)}>
                        <BellOutlined /> 批量催还{checked.length ? ' (' + checked.length + ')' : ''}</button>}
                </>}
                {query.q && <button className="adm-text" onClick={() => reset({ q: '' })}>清空</button>}
            </div>
            {fallback || (history ?
                <Grid data={data} go={go} headers={['发送时间', '读者', '图书 / ISBN', '应还日期', '发送时逾期', '操作人', '站内通知']}>
                    {data.items.map(r => <tr key={r.id}><td>{stamp(r.created_at)}</td><td>{r.username}</td>
                        <td>{r.name}<small>{r.isbn}</small></td><td>{r.due}</td><td>{r.days} 天</td><td>{r.operator}</td><td>{r.read ? '已读' : '未读'}</td></tr>)}
                </Grid> :
                <Grid data={data} go={page => { select([]); go(page); }}
                    headers={[...(allow ? [pick] : []), '读者', '图书 / ISBN', '册数', '应还日期', '状态', ...(allow ? ['最近提醒', '操作'] : [])]}>
                    {data.items.map(r => <tr key={r.id}>
                        {allow && <td><input type="checkbox" disabled={!!r.blocked} aria-label={'选择 ' + r.username + ' ' + r.name}
                            checked={checked.includes(r)} onChange={e => select(e.target.checked ? [...ids, r.loan_id] : ids.filter(v => v !== r.loan_id))} /></td>}
                        <td>{r.username}</td><td title={r.loan_id}>{r.name}<small>{r.isbn}</small></td><td>{r.copies}</td><td>{r.due}</td>
                        <td><span className={'catalog-state ' + (r.days > 7 ? 'empty' : r.days > 0 ? 'low' : '')}>
                            {r.days > 0 ? '逾期 ' + r.days + ' 天' : r.days === 0 ? '今天到期' : -r.days + ' 天后到期'}</span></td>
                        {allow && <><td>{r.last || '—'}{!!r.count && <small>共 {r.count} 次</small>}</td>
                            <td>{r.blocked || <button className="adm-text" onClick={() => open([r])}>催还</button>}</td></>}
                    </tr>)}
                </Grid>)}
        </section>
        {modal && <Remind rows={modal} close={close} done={() => { select([]); done(); }} />}
    </>;
}

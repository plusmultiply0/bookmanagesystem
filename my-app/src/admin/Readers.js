import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Drawer, Modal, message } from 'antd';
import { LeftOutlined, RightOutlined, SearchOutlined } from '@ant-design/icons';
import { memberApi } from '../api/session';
import { Cover, number, Tabs, useAdminData } from './query';

const lists = { people: '读者名册', loans: '借阅明细', saved: '收藏明细' };
const filters = { '': '全部读者', active: '未归还', pending: '归还待审批', overdue: '逾期未还', never: '从未借阅' };

function status(r) {
    if (r.status === 'returned') return r.overdue ? '逾期归还' : '已归还';
    if (r.status === 'unknown') return '无归还日期';
    if (r.status === 'pending') return '归还待审批';
    return r.overdue ? '逾期未还' : '在借';
}

function Book({ row }) {
    return <div className="adm-book"><Cover book={row} />
        <span><strong title={row.name}>{row.name}</strong><small>{[row.author, row.isbn || row.type].filter(Boolean).join(' · ')}</small></span>
    </div>;
}

function EditReader({ user, action, onClose, onSaved }) {
    const deleting = action === 'delete';
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const [confirm, setConfirm] = useState('');
    const [values, change] = useState({ sex: user.sex || '', tel: user.tel || '', intro: user.intro || '' });
    async function save() {
        if (busy || (deleting && confirm !== user.username)) return;
        setBusy(true);
        try {
            await memberApi.post(deleting ? '/todelusr' : '/toeditusr',
                { username: user.username, source: 'live', ...(deleting ? { confirm } : values) });
            message.success(deleting ? '已删除读者' : '读者资料已更新');
            onSaved(deleting);
        } catch (err) {
            setError(err.response?.data?.msg || '操作失败，请重试');
            setBusy(false);
        }
    }
    return <Modal open title={(deleting ? '删除读者 · ' : '编辑读者 · ') + user.username}
        cancelText="取消" okText={deleting ? '确认删除' : '保存资料'} confirmLoading={busy}
        okButtonProps={{ danger: deleting, disabled: deleting && confirm !== user.username }}
        onCancel={() => !busy && onClose()} onOk={save}>
        <div className="adm-form">
            {deleting ? <>
                <p>删除账号将清除个人资料、座右铭、收藏和借阅记录，无法撤销。</p>
                <label>输入读者名确认<input value={confirm} onChange={e => setConfirm(e.target.value)} /></label>
            </> : [['sex', '性别'], ['tel', '联系电话'], ['intro', '个人简介']].map(([name, label]) => {
                const props = { value: values[name], onChange: e => change({ ...values, [name]: e.target.value }) };
                return <label key={name}>{label}{name === 'intro' ?
                    <textarea {...props} rows={4} maxLength={300} /> : <input {...props} maxLength={30} />}</label>;
            })}
            {error && <p role="alert">{error}</p>}
        </div>
    </Modal>;
}

function Details({ source, username, revision, onSaved }) {
    const { data: u, fallback } = useAdminData('reader', { source, username }, revision);
    const [tab, setTab] = useState('loans');
    const [action, setAction] = useState('');
    if (fallback) return fallback;
    return <div className="adm-detail">
        <section>
            <h2>{u.username}</h2>
            <p>{source === 'sample' ? [u.group, u.activity, u.registered + ' 注册'].join(' · ') :
                [u.sex || '性别未填写', u.tel || '电话未填写'].join(' · ')}</p>
            {u.intro && <p>{u.intro}</p>}
            <div>{[['累计借阅', u.borrowed], ['当前收藏', u.collected], ['未归还', u.active], ['逾期未还', u.overdue]].map(([k, n]) =>
                <span key={k}><b>{number(n)}</b>{k}</span>)}</div>
        </section>
        <p className="adm-interests">借阅与收藏偏好 {u.tags.length ? u.tags.map(([k, n]) => <span key={k}>{k} · {n}</span>) : '暂无记录'}</p>
        {source === 'live' && <div className="adm-edit">
            <button onClick={() => setAction('edit')}>编辑资料</button>
            <button disabled={u.active > 0} title={u.active ? '还有图书未归还' : ''} onClick={() => setAction('delete')}>删除读者</button>
        </div>}
        <Tabs name="读者记录" options={{ loans: '借阅记录', saved: '当前收藏', recent: '最近动态' }} value={tab} onChange={setTab} />
        {tab === 'recent' && <p>{source === 'sample' ? '最近 50 条模拟操作' : '最近 50 条有日期的借还及收藏记录'}</p>}
        {!u[tab].length && <p className="adm-empty">暂无记录</p>}
        {u[tab].map((r, i) => tab === 'recent' ?
            <div className="adm-event" key={i}><small>{r.time}</small><span>{r.action}{r.reason && ' · ' + r.reason}</span><strong>{r.name}</strong></div> :
            <div className="adm-entry" key={i}>
                <Book row={r} />
                {tab === 'saved' ? <small>{r.date || '日期未记录'}</small> : <div>
                    <b className={r.overdue ? 'adm-late' : ''}>{status(r)}</b>
                    <small>{r.start} 借出</small><small>{r.end ? r.end + ' 归还' : r.due && r.due + ' 应还'}</small>
                </div>}
            </div>)}
        {action && source === 'live' && <EditReader user={u} action={action} onClose={() => setAction('')}
            onSaved={removed => { setAction(''); onSaved(removed); }} />}
    </div>;
}

function Rows({ result, tab, show, setPage }) {
    if (result.fallback) return result.fallback;
    const { items, page, total, pages } = result.data;
    if (!items.length) return <p className="adm-empty">没有符合条件的记录</p>;
    const headers = tab === 'people' ? ['读者', '主要偏好', '借阅', '收藏', '未归还', '最近借阅', '操作'] :
        tab === 'loans' ? ['读者', '书名', '借出日期', '应还 / 归还日期', '状态'] : ['读者', '书名', '收藏日期'];
    return <>
        <div className="adm-scroll">
            <table><thead><tr>{headers.map(k => <th key={k}>{k}</th>)}</tr></thead>
                <tbody>{items.map((r, i) => <tr key={i}>
                    <td><button className="adm-text" onClick={() => show(r.username)}>{r.username}</button>
                        {r.group && <small>{r.group}</small>}</td>
                    {tab === 'people' ? <>
                        <td>{r.tags.map(t => t[0]).join(' · ') || '—'}</td>
                        <td>{r.borrowed}</td><td>{r.collected}</td>
                        <td>{r.active} 册 {r.overdue > 0 && <small className="adm-late">逾期 {r.overdue} 笔</small>}
                            {r.pending > 0 && <small>待审 {r.pending} 笔</small>}</td>
                        <td>{r.latest || '—'}</td><td><button className="adm-text" onClick={() => show(r.username)}>查看详情</button></td>
                    </> : <>
                        <td><Book row={r} /></td>
                        {tab === 'loans' ? <><td>{r.start}</td><td>{r.end || r.due || '—'}</td>
                            <td className={r.overdue ? 'adm-late' : ''}>{status(r)}</td></> : <td>{r.date || '未记录'}</td>}
                    </>}
                </tr>)}</tbody>
            </table>
        </div>
        <div className="adm-pager">
            <span>共 {number(total)} 条</span>
            <button aria-label="上一页" disabled={page <= 1} onClick={() => setPage(page - 1)}><LeftOutlined /></button>
            <select aria-label="页码" value={page} onChange={e => setPage(e.target.value)}>
                {Array.from({ length: pages }, (_, i) => <option key={i} value={i + 1}>{i + 1} / {pages}</option>)}
            </select>
            <button aria-label="下一页" disabled={page >= pages} onClick={() => setPage(page + 1)}><RightOutlined /></button>
        </div>
    </>;
}

export default function Readers({ source, revision }) {
    const [params, setParams] = useSearchParams();
    const [version, refresh] = useState(0);
    const tab = Object.keys(lists).includes(params.get('tab')) ? params.get('tab') : 'people';
    const status = tab === 'people' && Object.keys(filters).includes(params.get('status')) ? params.get('status') : '';
    const q = params.get('q') || '';
    const username = params.get('reader');
    const key = revision + '-' + version;
    const field = source === 'sample' ? 'isbn' : 'book_id';
    const book = tab !== 'people' && params.get(field);
    const result = useAdminData('readers', { source, tab, q, status, page: params.get('page') || '1',
        ...(book ? { [field]: book } : {}) }, key);
    function update(changes, replace = false) {
        const next = new URLSearchParams(params);
        Object.entries(changes).forEach(([k, v]) => v ? next.set(k, v) : next.delete(k));
        setParams(next, { replace });
    }
    return <section className="adm-panel adm-readers">
        <Tabs name="记录类型" options={lists} value={tab} onChange={t => update({ tab: t, q: '', status: '', page: '', book_id: '', isbn: '' })} />
        <div className="adm-search">
            <form key={q + tab} onSubmit={e => { e.preventDefault(); update({ q: e.currentTarget.elements.query.value.trim(), page: '' }); }}>
                <SearchOutlined />
                <input name="query" type="search" defaultValue={q} aria-label="搜索记录" maxLength={100}
                    placeholder={tab === 'people' ? '输入读者名' : '输入读者名或书名'} />
                <button>搜索</button>
            </form>
            {tab === 'people' && <select aria-label="借阅状态" value={status} onChange={e => update({ status: e.target.value, page: '' })}>
                {Object.entries(filters).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
            </select>}
            {book && <span>{source === 'sample' ? 'ISBN ' : '馆藏编号 '}{book}</span>}
            {(book || q || status) && <button className="adm-text" onClick={() => update({ q: '', status: '', page: '', book_id: '', isbn: '' })}>重置</button>}
        </div>
        <Rows result={result} tab={tab} show={reader => update({ reader })} setPage={page => update({ page })} />
        <Drawer title="读者详情" placement="right" width="min(540px, 100vw)" open={!!username}
            onClose={() => update({ reader: '' }, true)}>
            {username && <Details key={username} username={username} source={source} revision={key}
                onSaved={removed => { if (removed) update({ reader: '' }, true); refresh(v => v + 1); }} />}
        </Drawer>
    </section>;
}

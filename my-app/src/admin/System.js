import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Drawer, Modal, message } from 'antd';
import {
    CheckCircleOutlined, ClockCircleOutlined, FileSearchOutlined, HistoryOutlined, SearchOutlined,
    SyncOutlined, WarningOutlined,
} from '@ant-design/icons';
import { memberApi } from '../api/session';
import { number, useAdminData } from './query';
import { Grid } from './Operations';

const time = value => value?.replace('T', ' ').slice(0, 19) || '—';
const modes = { auto: '自动同步', check: '检查索引', sync: '增量同步', rebuild: '全量重建' };
const states = { idle: '空闲', running: '执行中', pending: '等待执行', retry: '等待重试' };

function Result({ value }) {
    const names = { success: '成功', failed: '失败', running: '执行中' };
    return <span className={'catalog-state ' + (value === 'failed' ? 'empty' : value === 'running' ? 'low' : '')}>{names[value]}</span>;
}

function Detail({ id }) {
    const { data: row, fallback } = useAdminData('operation-logs', { id }, 0);
    if (fallback) return fallback;
    return <div className="sys-detail">
        <header><b>{row.action}</b><Result value={row.result} /></header>
        <dl>{[['操作人', row.operator], ['操作时间', time(row.time)], ['业务类型', row.group],
            ['操作对象', row.target], ['ISBN', row.isbn], ['操作说明', row.summary]].map(([label, value]) =>
            value && <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
        {!!row.changes.length && <>
            <h3>字段变化</h3>
            <table><thead><tr><th>字段</th><th>修改前</th><th>修改后</th></tr></thead>
                <tbody>{row.changes.map(r => <tr key={r.field}><th>{r.field}</th><td>{r.before || '—'}</td><td>{r.after || '—'}</td></tr>)}</tbody>
            </table>
        </>}
        {row.group === '读者' && <p>读者资料仅显示填写与变更状态。</p>}
    </div>;
}

export function OperationLogs({ revision }) {
    const [filters, setFilters] = useState({ page: 1 });
    const [selected, choose] = useState(null);
    const { data, fallback } = useAdminData('operation-logs', filters, revision);
    const [groups, setGroups] = useState([]);
    useEffect(() => { if (data?.groups) setGroups(data.groups); }, [data]);
    function search(event) {
        event.preventDefault();
        setFilters({ ...Object.fromEntries(new FormData(event.currentTarget)), page: 1 });
    }
    return <section className="adm-panel adm-readers ops-panel sys-logs">
        <div className="adm-heading"><h2>馆务操作记录</h2><small>北京时间 · 读者资料已脱敏</small></div>
        <form className="sys-filters" onSubmit={search} onReset={() => setFilters({ page: 1 })}>
            <label>操作人<input type="search" name="operator" maxLength={30} placeholder="管理员账号" /></label>
            <label>业务类型<select name="group"><option value="">全部业务</option>
                {groups.map(group => <option key={group}>{group}</option>)}</select></label>
            <label>操作结果<select name="result"><option value="">全部结果</option>
                <option value="success">成功</option><option value="failed">失败</option></select></label>
            <label>开始日期<input name="start" type="date" /></label>
            <label>结束日期<input name="end" type="date" /></label>
            <div className="ops-actions"><button className="catalog-primary"><SearchOutlined /> 查询</button>
                <button type="reset">重置</button></div>
        </form>
        {fallback || (!data.total ? <div className="sys-empty"><HistoryOutlined /><b>暂无符合条件的操作记录</b>
            <span>管理操作完成后，记录会显示在这里。</span></div> :
            <Grid data={data} headers={['时间', '操作人', '业务类型', '操作', '操作对象', '结果', '详情']}
                go={page => setFilters({ ...filters, page })}>
                {data.items.map(row => <tr key={row.id}>
                    <td>{time(row.time)}</td><td>{row.operator}</td><td>{row.group}</td><td>{row.action}</td>
                    <td className="ops-note">{row.target}{row.summary && <small title={row.summary}>{row.summary}</small>}</td>
                    <td><Result value={row.result} /></td>
                    <td><button className="adm-text" onClick={() => choose(row.id)}>查看详情</button></td>
                </tr>)}
            </Grid>)}
        {selected && <Drawer title={'操作详情 #' + selected} open width="min(650px, 100vw)" onClose={() => choose(null)}>
            <Detail id={selected} />
        </Drawer>}
    </section>;
}

function Coverage({ data }) {
    return <>
        <div className="adm-heading"><h2>检索索引覆盖</h2>
            {data.healthy ? <b className="sys-ok"><CheckCircleOutlined /> 校验正常</b> :
                <b className="adm-late"><WarningOutlined /> 需要维护</b>}</div>
        <p className="sys-books">正式馆藏 <b>{number(data.books)}</b> 种　可检索 <b>{number(data.total)}</b> 种
            {data.books > data.total && <span>　已跳过 {data.books-data.total} 种空文本书目</span>}</p>
        {[['vector', '向量索引'], ['bm25', 'BM25 索引']].map(([key, label]) => {
            const row = data[key];
            const pct = data.total ? row.matched * 100 / data.total : null;
            return <div className="sys-index" key={key}>
                <div><strong>{label}</strong><span>{number(row.matched)} / {number(data.total)}</span>
                    <b>{pct === null ? '—' : Number(pct.toFixed(2)) + '%'}</b></div>
                <div className="sys-track"><div style={{ width: (pct || 0) + '%' }} /></div>
                <small>缺失 {row.missing}　过期 {row.stale}　多余 {row.extra}</small>
                {row.error && <p className="adm-late">{row.error}</p>}
            </div>;
        })}
        <div className="sys-counts">{[['缺失', data.missing], ['过期', data.stale], ['多余', data.extra]].map(([label, n]) =>
            <span key={label}>{label}书目 <b className={n ? 'adm-late' : ''}>{number(n)}</b></span>)}</div>
        <small>每项按馆藏编号合并两个索引中的相同记录。</small>
    </>;
}

function TaskTable({ tasks, go }) {
    return <section className="adm-panel adm-readers ops-panel">
        <div className="adm-heading"><h2>维护历史</h2><Link className="adm-text" to="/home/operationLogs">操作日志 →</Link></div>
        <Grid data={tasks} go={go} headers={['开始时间', '任务', '操作人', '状态', '耗时', '结果与重试']}>
            {tasks.items.map(row => <tr key={row.id}>
                <td>{time(row.started_at)}</td><td>{modes[row.mode]}</td><td>{row.operator}</td>
                <td><Result value={row.status} /></td>
                <td>{row.duration_ms == null ? '—' : row.duration_ms < 1000 ? row.duration_ms + ' ms' : (row.duration_ms/1000).toFixed(1) + ' s'}</td>
                <td className="ops-note">{row.reason || (row.coverage ?
                    '向量 ' + row.coverage.vector.matched + '/' + row.coverage.total + ' · BM25 ' + row.coverage.bm25.matched + '/' + row.coverage.total : '正在执行')}
                    {row.retry_at && <small>计划重试 {time(row.retry_at)}</small>}</td>
            </tr>)}
        </Grid>
    </section>;
}

// 轮询只读取任务元数据。任务结束后再读取两份索引，避免每次轮询重新加载文件。
function useTasks(page, revision, nonce) {
    const [tasks, setTasks] = useState(null);
    const [error, setError] = useState('');
    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        let timer;
        async function read() {
            let delay = 12000;
            try {
                const { data } = await memberApi.get('/api/admin/index-tasks?page=' + page, { signal });
                if (signal.aborted) return;
                setTasks(data);
                setError('');
                if (data.state !== 'idle') delay = 1800;
            } catch (err) {
                if (!signal.aborted) setError(err.response?.data?.msg || '无法读取索引任务，请刷新重试');
            } finally {
                if (!signal.aborted) timer = setTimeout(read, delay);
            }
        }
        read();
        return () => { controller.abort(); clearTimeout(timer); };
    }, [page, revision, nonce]);
    return { tasks, error };
}

export function IndexMonitor({ revision }) {
    const [page, go] = useState(1);
    const [nonce, refresh] = useState(0);
    const [busy, setBusy] = useState(false);
    const [confirm, setConfirm] = useState(null);
    const { tasks, error } = useTasks(page, revision, nonce);
    const stamp = tasks?.state === 'running' ? 'running' : tasks?.latest || 0;
    const { data, fallback } = useAdminData('index-status', {}, revision + '-' + stamp);
    const disabled = !!error || busy || !tasks || ['pending', 'running'].includes(tasks.state);
    async function start(mode) {
        if (disabled) return;
        setBusy(true);
        try {
            const request = { source: 'live', mode };
            if (mode === 'rebuild') request.confirmation = confirm;
            const { data } = await memberApi.post('/api/admin/index-tasks', request);
            message.success(data.msg);
            setConfirm(null);
            go(1);
        } catch (err) {
            message.error(err.response?.data?.msg || '提交结果未知，请核对维护历史');
        } finally {
            setBusy(false);
            refresh(n => n + 1);
        }
    }
    return <>
        <div className="sys-columns">
            <section className="adm-panel">{fallback || <Coverage data={data} />}</section>
            <section className="adm-panel sys-tools">
                <div className="adm-heading"><h2>同步任务</h2><ClockCircleOutlined /></div>
                {error && <p role="alert" className="adm-late">{error}</p>}
                {tasks ? <dl>
                    <div><dt>自动同步</dt><dd>{tasks.enabled ? '已开启' : '已关闭'}</dd></div>
                    <div><dt>当前状态</dt><dd><span className={'catalog-state ' + (tasks.state === 'retry' ? 'low' : '')}>{states[tasks.state]}</span></dd></div>
                    <div><dt>最近同步成功</dt><dd>{time(tasks.lastSync)}</dd></div>
                    {tasks.retryAt && <div><dt>下次重试</dt><dd>{time(tasks.retryAt)}</dd></div>}
                </dl> : !error && <p role="status">正在读取任务…</p>}
                <div className="sys-run">
                    <button disabled={disabled} onClick={() => start('check')}><FileSearchOutlined /> 检查索引</button>
                    <button disabled={disabled} className="catalog-primary" onClick={() => start('sync')}><SyncOutlined spin={tasks?.state === 'running'} /> 增量同步</button>
                </div>
                <div className="sys-rebuild"><small>全量重建会重新编码全部书目</small>
                    <button disabled={disabled} onClick={() => setConfirm('')}>全量重建</button></div>
            </section>
        </div>
        {tasks && <TaskTable tasks={tasks} go={go} />}
        {confirm !== null && <Modal open title="确认全量重建检索索引？" okText="确认重建" cancelText="取消"
            confirmLoading={busy} okButtonProps={{ disabled: disabled || confirm !== '全量重建', danger: true }}
            onOk={() => start('rebuild')} onCancel={() => !busy && setConfirm(null)}>
            <div className="catalog-form ops-dialog">
                <p>将重新生成正式馆藏的向量和 BM25 索引。任务可能耗时较长，校验通过后才会备份并替换旧文件。</p>
                <label>请输入“全量重建”确认<input value={confirm} onChange={e => setConfirm(e.target.value)} /></label>
            </div>
        </Modal>}
    </>;
}

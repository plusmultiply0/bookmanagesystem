import { useState } from 'react';
import { Drawer, Modal, Pagination, message } from 'antd';
import { DownloadOutlined, UploadOutlined, HistoryOutlined } from '@ant-design/icons';
import { memberApi } from '../api/session';
import { useAdminData } from './query';
import { bookColumns, parseBooks, saveRows } from './bookFiles';

const labels = { new: '可新增', duplicate: '重复', conflict: '冲突', error: '错误', edition: '同名待确认', imported: '已入馆', skipped: '已跳过' };
const template = { name: '', isbn: '', author: '', type: '', publish: '', pubdate: '', price: '', number: 1, intro: '' };
const reportFields = { position: '序号', name: '书名', isbn: 'ISBN', status: '状态', reason: '详情' };

function Report({ items, confirmed, toggle }) {
    const [page, setPage] = useState(1);
    const [status, filter] = useState('');
    const rows = status ? items.filter(r => r.status === status) : items;
    const counts = items.reduce((totals, row) => ({ ...totals, [row.status]: (totals[row.status] || 0) + 1 }), {});
    const download = () => saveRows(items.map(r => ({ ...r, status: labels[r.status] })), reportFields, '逐条校验报告')
        .catch(() => message.error('报告下载失败'));
    return <>
        <div className="ops-actions ops-results">
            <select aria-label="按结果筛选" value={status} onChange={e => { filter(e.target.value); setPage(1); }}>
                <option value="">共 {items.length} 条</option>
                {Object.entries(counts).map(([key, n]) => <option key={key} value={key}>{labels[key]} {n}</option>)}
            </select>
            <span>{Object.entries(counts).map(([k, n]) => labels[k] + ' ' + n).join(' · ')}</span>
            <button onClick={download}>下载报告</button>
        </div>
        <div className="ops-table"><table>
            <thead><tr><th>序号</th><th>图书 / ISBN</th><th>校验结果</th><th>说明</th></tr></thead>
            <tbody>{rows.slice(10 * (page - 1), 10 * page).map(r => <tr key={r.position}>
                <td>{r.position}</td><td>{r.name || '—'}<small>{r.isbn} {r.cover && ' · 有封面'}</small></td>
                <td><span className={'catalog-state ' + (['conflict', 'error'].includes(r.status) ? 'empty' :
                    ['new', 'imported'].includes(r.status) ? '' : 'low')}>{labels[r.status]}</span></td>
                <td>{r.reason}{r.status === 'edition' && <label><input type="checkbox" checked={confirmed.includes(r.position)}
                    onChange={() => toggle(r.position)} /> 确认为另一版本</label>}</td>
            </tr>)}</tbody>
        </table></div>
        <Pagination current={page} total={rows.length} onChange={setPage} hideOnSinglePage showSizeChanger={false} />
    </>;
}

function History() {
    const [page, setPage] = useState(1);
    const [id, detail] = useState(null);
    const { data, fallback } = useAdminData('import-history', id ? { id } : { page }, 0);
    return <>
        {id && <button className="ops-back" onClick={() => detail(null)}>← 返回批次列表</button>}
        {fallback || (id ? <><h3>{data.batch.filename}</h3><Report items={data.items} /></> :
            !data.items.length ? <p className="adm-empty">暂无导入记录</p> : <>
                <div className="ops-table"><table><thead><tr><th>文件 / 时间</th><th>操作人</th><th>新增 / 跳过 / 失败</th><th>封面</th><th>报告</th></tr></thead>
                    <tbody>{data.items.map(b => <tr key={b.id}><td>{b.filename}<small>{b.created_at.replace('T', ' ')}</small></td>
                        <td>{b.operator}</td><td>{b.imported} / {b.total-b.imported-b.failed} / {b.failed}</td><td>{b.covers}</td>
                        <td><button onClick={() => detail(b.id)}>查看</button></td></tr>)}</tbody></table></div>
                <Pagination current={page} total={data.total} onChange={setPage} hideOnSinglePage showSizeChanger={false} />
            </>)}
    </>;
}

function Import({ done, busy, setBusy }) {
    const [file, setFile] = useState();
    const [zip, setZip] = useState();
    const [report, setReport] = useState();
    const [confirmed, select] = useState([]);
    const [error, setError] = useState('');
    const reset = () => { setReport(null); select([]); setError(''); };
    const count = report?.items.filter(r => r.status === 'new').length + confirmed.length;
    async function send(confirm) {
        setError('');
        setBusy(true);
        try {
            const rows = confirm ? report.rows : await parseBooks(file);
            if (!rows.length || rows.length > 2000) throw Error('请上传 1 至 2000 条书目');
            if (zip && zip.size > 64 * 1024 * 1024) throw Error('封面 ZIP 请控制在 64 MB 以内');
            const body = new FormData();
            const payload = { filename: file.name, source: 'live', rows, token: report?.token, confirmed };
            body.set('source', 'live');
            body.set('payload', new Blob([JSON.stringify(payload)], { type: 'application/json' }), 'books.json');
            if (zip) body.set('covers', zip);
            const { data } = await memberApi.post('/api/admin/import-' + (confirm ? 'confirm' : 'preview'), body, { timeout: 120000 });
            setReport({ ...data, rows });
            if (confirm) done();
        } catch (err) {
            setError(err.response?.data?.msg || (err instanceof SyntaxError ? 'JSON 格式有误，请参考模板' :
                err.isAxiosError ? '请求未确认，请先核对导入记录' : err.message));
        } finally { setBusy(false); }
    }
    const download = format => saveRows(format === 'json' ? [template] : [], bookColumns, '馆藏导入模板', format)
        .catch(() => setError('模板下载失败，请重试'));
    return <div className="catalog-form">
        {!report ? <>
            <div className="ops-actions"><b>下载模板</b>
                <button disabled={busy} onClick={() => download('xlsx')}>Excel 模板</button>
                <button disabled={busy} onClick={() => download('json')}>JSON 模板</button>
            </div>
            <p>每批 1–2,000 条，必填书名、ISBN、作者和可借库存。Excel 仅读取首张工作表。</p>
            <label className="ops-file">书目文件 · XLSX、UTF-8 CSV 或 JSON（12 MB 以内）
                <input type="file" accept=".xlsx,.csv,.json" disabled={busy} onChange={e => setFile(e.target.files[0])} /></label>
            <label className="ops-file">选填封面 · ZIP（64 MB 以内）
                <input type="file" accept=".zip" disabled={busy} onChange={e => setZip(e.target.files[0])} />
                <small>文件名使用 ISBN，支持 JPG、PNG 和 WebP，单张最多 5 MB。仅写入新增书目的匹配封面。</small>
            </label>
            <footer><button className="catalog-primary" disabled={busy || !file} onClick={() => send(false)}>{busy ? '正在校验…' : '预览并校验'}</button></footer>
        </> : <>
            <h3>{file.name}</h3>
            {report.batch ? <p role="status">已新增 {report.batch.imported} 种图书，保存 {report.batch.covers} 张封面。</p> :
                <p>确认后直接加入正式馆藏。已有 ISBN、冲突及错误行均跳过。同名书须逐条确认版本。</p>}
            <Report key={report.batch?.id || 'preview'} items={report.items} confirmed={confirmed}
                toggle={i => !busy && select(confirmed.includes(i) ? confirmed.filter(k => k !== i) : [...confirmed, i])} />
            <footer><button disabled={busy} onClick={() => { setFile(null); setZip(null); reset(); }}>重新选择文件</button>
                {!report.batch && <button className="catalog-primary" disabled={busy || !count} onClick={() => send(true)}>
                    {busy ? '正在入馆…' : '确认入馆 ' + count + ' 种'}</button>}</footer>
        </>}
        {error && <p role="alert" className="catalog-error">{error}</p>}
    </div>;
}

export default function CatalogBatch({ filters, selected, done }) {
    const [panel, open] = useState('');
    const [scope, setScope] = useState('filtered');
    const [format, setFormat] = useState('xlsx');
    const [busy, setBusy] = useState(false);
    async function download() {
        setBusy(true);
        try {
            const params = new URLSearchParams({ source: 'live', export: 1, ...(scope === 'filtered' ? filters : {}) });
            if (scope === 'selected') params.set('ids', selected.join(','));
            const { data } = await memberApi.get('/api/admin/books?' + params, { timeout: 30000 });
            if (!data.items.length) { message.info('没有可导出的图书'); return; }
            await saveRows(data.items, bookColumns, '馆藏目录', format);
            open('');
        } catch { message.error('导出失败，请重试'); }
        finally { setBusy(false); }
    }
    return <>
        <button onClick={() => open('批量导入')}><UploadOutlined /> 批量导入</button>
        <button onClick={() => open('导入记录')}><HistoryOutlined /> 导入记录</button>
        <button onClick={() => { setScope(selected.length ? 'selected' : 'filtered'); open('导出馆藏'); }}>
            <DownloadOutlined /> 导出{selected.length ? ' (' + selected.length + ')' : ''}</button>
        {panel === '导出馆藏' ? <Modal open title={panel} okText="下载文件" cancelText="取消" onCancel={() => !busy && open('')}
            onOk={download} confirmLoading={busy}>
            <div className="catalog-fields ops-export">
                <label>导出范围<select value={scope} onChange={e => setScope(e.target.value)}>
                    <option value="filtered">当前筛选结果（跨页）</option><option value="all">全部馆藏</option>
                    <option value="selected" disabled={!selected.length}>已勾选的 {selected.length} 种</option></select></label>
                <label>文件格式<select value={format} onChange={e => setFormat(e.target.value)}>
                    <option value="xlsx">Excel</option><option value="json">JSON</option><option value="csv">CSV</option></select></label>
            </div>
        </Modal> : panel && <Drawer open title={panel} width="min(810px, 100vw)" onClose={() => !busy && open('')}>
            {panel === '批量导入' ? <Import busy={busy} setBusy={setBusy} done={done} /> : <History />}
        </Drawer>}
    </>;
}

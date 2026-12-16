import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Drawer, Modal, message } from 'antd';
import {
    AuditOutlined, BookOutlined, CheckCircleOutlined, LeftOutlined, PictureOutlined,
    PlusOutlined, ReadOutlined, RightOutlined, SearchOutlined, WarningOutlined,
} from '@ant-design/icons';
import { memberApi } from '../api/session';
import { Cover, number, useAdminData } from './query';
import CatalogBatch from './CatalogBatch';
import './Catalog.css';

const statuses = { '': '全部库存', scarce: '库存不足（0–3 册）', normal: '库存正常', low: '库存偏低', empty: '暂无库存' };
const sorts = { new: '最新入馆', title: '书名升序', few: '可借量从少到多', many: '可借量从多到少' };
const level = (n, limit) => !n ? 'empty' : n < limit ? 'low' : 'normal';
const fields = [
    ['name', '书名', 50], ['isbn', 'ISBN', 22], ['author', '作者', 50], ['type', '分类', 30],
    ['publish', '出版社', 40], ['pubdate', '出版日期', 10], ['price', '定价（元）', 20], ['number', '可借库存（册）', 9],
];

function Editor({ book, onDone, close }) {
    const [file, setFile] = useState(null);
    const [preview, setPreview] = useState('');
    const [error, setError] = useState('');
    const [busy, setBusy] = useState(false);
    const lock = useRef(false);
    useEffect(() => {
        if (!file) { setPreview(''); return; }
        const url = URL.createObjectURL(file);
        setPreview(url);
        return () => URL.revokeObjectURL(url);
    }, [file]);
    async function submit(event) {
        event.preventDefault();
        if (lock.current) return;
        const values = Object.fromEntries(new FormData(event.currentTarget));
        if (!values.name.trim()) { setError('请填写书名'); return; }
        if (book) Object.assign(values, { book_id: book.book_id, version: book.version });
        const body = new FormData();
        body.set('payload', JSON.stringify({ ...values, source: 'live' }));
        if (file) body.set('cover', file);
        lock.current = true;
        setBusy(true);
        setError('');
        try {
            const { data } = await memberApi.post(book ? '/toeditbook' : '/toaddnewbook', body, { timeout: 30000 });
            message.success(data.msg);
            onDone();
        } catch (err) {
            setError(err.response?.data?.msg || '保存结果未确认，请刷新后核对');
            setBusy(false);
            lock.current = false;
        }
    }
    return <form className="catalog-form" onSubmit={submit}>
        <div className="catalog-upload">
            {preview ? <img alt="封面预览" src={preview} /> : book ? <Cover book={book} /> : <PictureOutlined />}
            <div><label className="catalog-file">{book || file ? '更换封面' : '上传封面'}
                <input type="file" accept="image/jpeg,image/png,image/webp" onChange={e => {
                    const pick = e.target.files[0];
                    e.target.value = '';
                    if (!pick) return;
                    if (pick.size > 5 * 1024 * 1024) { setError('封面不能超过 5 MB'); return; }
                    setFile(pick);
                    setError('');
                }} /></label>
                {file && <button type="button" className="adm-text" onClick={() => setFile(null)}>撤销选择</button>}
                <small>{file ? file.name : '选填，支持 JPG、PNG、WebP，最大 5 MB'}</small>
            </div>
        </div>
        <div className="catalog-fields">{fields.map(([key, label, max]) =>
            <label key={key}>{label}
                <input name={key} required={['name', 'isbn', 'number'].includes(key)} maxLength={max}
                    readOnly={key === 'isbn' && !!book} defaultValue={book?.[key] ?? (key === 'number' ? '1' : '')}
                    inputMode={key === 'number' ? 'numeric' : key === 'price' ? 'decimal' : 'text'}
                    placeholder={key === 'pubdate' ? '年、年-月或年-月-日' : key === 'isbn' ? 'ISBN-10 或 ISBN-13' : ''}
                    pattern={key === 'number' ? '[0-9]+' : key === 'price' ? '[0-9]+([.][0-9]{1,2})?' : undefined} />
            </label>)}
        </div>
        <label>内容简介<textarea name="intro" maxLength={3000} defaultValue={book?.intro || ''} rows={5} /></label>
        <small>{book ? 'ISBN 用于关联收藏与封面，不能在此更换。' : '同名不同版本可分别录入。通过信息审核后，图书才会进入正式馆藏。'}</small>
        {error && <p className="catalog-error" role="alert">{error}</p>}
        <footer><button type="button" disabled={busy} onClick={close}>取消</button>
            <button className="catalog-primary" disabled={busy}>{busy ? '正在保存…' : book ? '保存修改' : '提交审核'}</button></footer>
    </form>;
}

function BookPanel({ selected, source, revision, open, onDone, close }) {
    const { data: b, fallback } = useAdminData('book', { source, ...selected.id }, revision);
    if (fallback) return fallback;
    if (selected.mode === 'edit') return <Editor book={b} onDone={onDone} close={close} />;
    const list = '/home/readerManage?' + new URLSearchParams({ source, ...selected.id });
    return <div className="catalog-info">
        <div className="catalog-jacket"><Cover book={b} version={revision} /><div>
            <h2>{b.name}</h2><p>{b.author || '作者未记录'}</p><small>ISBN {b.isbn}</small>
        </div></div>
        <div className="catalog-figures">
            <span>可借库存<strong>{number(b.number)} 册</strong></span>
            <span>未归还<strong>{number(b.active)} 册</strong></span>
            <Link to={list + '&tab=loans'}>累计借阅 <RightOutlined /><strong>{number(b.borrowed)} 次</strong></Link>
            <Link to={list + '&tab=saved'}>当前收藏 <RightOutlined /><strong>{number(b.collected)} 条</strong></Link>
        </div>
        <dl>{[['type', '分类'], ['publish', '出版社'], ['pubdate', '出版日期'], ['price', '定价']].map(([key, label]) =>
            <div key={key}><dt>{label}</dt><dd>{b[key] ? b[key] + (key === 'price' ? ' 元' : '') : '未记录'}</dd></div>)}</dl>
        <h3>内容简介</h3><p className="catalog-intro">{b.intro || '暂无简介'}</p>
        {source === 'live' && <footer><button className="catalog-primary" onClick={() => open(b, 'edit')}>编辑图书</button></footer>}
    </div>;
}

function DeleteBook({ book, close, onDone }) {
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    async function remove() {
        if (busy) return;
        setBusy(true);
        try {
            await memberApi.post('/delbook', { source: 'live', book_id: book.book_id, isbn: book.isbn, version: book.version });
            message.success('已移除馆藏');
            onDone();
        } catch (err) {
            setError(err.response?.data?.msg || '删除结果未确认，请刷新后核对');
            setBusy(false);
        }
    }
    return <Modal open title="确认删除馆藏？" okText="确认删除" okButtonProps={{ danger: true }} cancelText="取消"
        onCancel={close} onOk={remove} confirmLoading={busy}>
        <p><strong>《{book.name}》</strong>　ISBN {book.isbn}</p>
        <p>将移除该版本及相关收藏，保留借阅历史。在借或归还待审的图书无法删除。</p>
        {error && <p role="alert" className="catalog-error">{error}</p>}
    </Modal>;
}

function Totals({ stats, sample, filter }) {
    return <div className="adm-totals catalog-totals">
        <button onClick={() => filter('')}><span><BookOutlined />馆藏种类</span><strong>{number(stats.books)}</strong><small>全部书目</small></button>
        <div><span><ReadOutlined />可借库存</span><strong>{number(stats.available)}</strong><small>册 · 当前可借</small></div>
        <button onClick={() => filter('scarce')}><span><WarningOutlined />库存不足</span>
            <strong>{number(stats.low + stats.empty)}</strong><small>可借不足 {stats.threshold || 4} 册，含缺货 {number(stats.empty)} 种</small></button>
        {sample ? <button onClick={() => filter('normal')}><span><CheckCircleOutlined />库存正常</span>
            <strong>{number(stats.books - stats.low - stats.empty)}</strong><small>可借 4 册及以上</small></button> :
            <Link to="/home/infoCheck"><span><AuditOutlined />新书待审</span><strong>{number(stats.pending)}</strong><small>前往信息审核 <RightOutlined /></small></Link>}
    </div>;
}

export default function Catalog({ source, revision }) {
    const [params, setParams] = useSearchParams();
    const [changes, refresh] = useState(0);
    const [selected, select] = useState(null);
    const [deleting, setDeleting] = useState(null);
    const [checked, check] = useState([]);
    const sample = source === 'sample';
    const q = params.get('q') || '';
    const category = params.get('category') || '';
    const stock = params.get('stock') || '';
    const sort = params.get('sort') || 'new';
    const version = revision + '-' + changes;
    const { data, fallback } = useAdminData('books', { source, q, category, stock, sort, page: params.get('page') || 1 }, version);
    const limit = data?.stats.threshold || 4;
    useEffect(() => { check([]); }, [q, category, stock, version]);
    const toggle = (ids, on) => check(current => on ? Array.from(new Set([...current, ...ids])) : current.filter(id => !ids.includes(id)));
    const update = values => {
        const next = new URLSearchParams(params);
        Object.entries({ page: '', ...values }).forEach(([k, v]) => v ? next.set(k, v) : next.delete(k));
        setParams(next);
    };
    const filter = stock => update({ q: '', category: '', sort: '', stock });
    const close = () => { select(null); setDeleting(null); };
    const done = () => { close(); refresh(n => n + 1); };
    const open = (row, mode) => select({ id: sample ? { isbn: row.isbn } : { book_id: row.book_id }, mode });
    const panel = { add: '新增图书', edit: '编辑图书', view: '图书详情' };
    return <>
        {data && <Totals stats={data.stats} sample={sample} filter={filter} />}
        <section className="adm-panel catalog-panel">
            <div className="adm-heading"><h2>馆藏目录 {data && <small>共 {number(data.total)} 种</small>}</h2>
                {sample ? <small>模拟快照 · 仅供查看</small> :
                    <div className="ops-actions">
                        <CatalogBatch filters={{ q, category, stock, sort }} selected={checked} done={done} />
                        <button className="catalog-primary" onClick={() => select({ mode: 'add' })}><PlusOutlined /> 新增图书</button>
                    </div>}
            </div>
            <div className="adm-search catalog-tools">
                <form key={q} onSubmit={e => { e.preventDefault(); update({ q: e.currentTarget.elements.query.value.trim() }); }}>
                    <SearchOutlined /><input type="search" aria-label="搜索图书" name="query" defaultValue={q} maxLength={100} placeholder="书名、作者、ISBN 或出版社" />
                    <button>搜索</button>
                </form>
                <select aria-label="图书分类" value={category} onChange={e => update({ category: e.target.value })}>
                    <option value="">全部分类</option>{(data?.categories || []).map(c => <option key={c}>{c}</option>)}
                </select>
                <select aria-label="库存状态" value={stock} onChange={e => update({ stock: e.target.value })}>
                    {Object.entries(statuses).map(([v, label]) => <option value={v} key={v}>{v === 'scarce' ? '库存不足（0–' + (limit-1) + ' 册）' : label}</option>)}
                </select>
                <select aria-label="排序方式" value={sort} onChange={e => update({ sort: e.target.value })}>
                    {Object.entries(sorts).map(([v, label]) => <option value={v} key={v}>{label}</option>)}
                </select>
                {(q || category || stock || sort !== 'new') && <button className="adm-text" onClick={() => filter('')}>重置</button>}
            </div>
            {fallback || (!data.items.length ? <p className="adm-empty">没有符合条件的图书</p> :
                <table className="catalog-table"><thead><tr>
                    <th>{!sample && <input type="checkbox" aria-label="选择本页图书" checked={data.items.every(b => checked.includes(b.book_id))}
                        onChange={e => toggle(data.items.map(b => b.book_id), e.target.checked)} />} 图书 / 作者</th>
                    <th>ISBN</th><th>分类</th><th>可借库存</th><th>状态</th><th>操作</th>
                </tr></thead><tbody>{data.items.map(b => <tr key={b.book_id ?? b.isbn}>
                    <td><div className="ops-pick">{!sample && <input type="checkbox" checked={checked.includes(b.book_id)}
                        aria-label={'选择 ' + b.name + ' ' + b.isbn} onChange={e => toggle([b.book_id], e.target.checked)} />}
                        <button className="adm-book" onClick={() => open(b, 'view')}>
                        <Cover book={b} version={version} /><span><strong title={b.name}>{b.name}</strong>
                            <small>{b.author || '作者未记录'}</small><small className="catalog-code">{b.isbn}</small></span></button></div></td>
                    <td>{b.isbn}</td><td>{b.type || '—'}</td><td>{number(b.number)} 册</td>
                    <td><span className={'catalog-state ' + level(b.number, limit)}>{statuses[level(b.number, limit)]}</span></td>
                    <td><div className="catalog-actions"><button onClick={() => open(b, 'view')}>详情</button>
                        {!sample && <><button onClick={() => open(b, 'edit')}>编辑</button>
                            <button onClick={() => setDeleting(b)}>删除</button></>}</div></td>
                </tr>)}</tbody></table>)}
            {data && data.total > 0 && <div className="adm-pager"><span>共 {number(data.total)} 种 · 每页 10 种</span>
                <button aria-label="上一页" disabled={data.page === 1} onClick={() => update({ page: data.page - 1 })}><LeftOutlined /></button>
                <select aria-label="页码" value={data.page} onChange={e => update({ page: e.target.value })}>
                    {Array.from({ length: data.pages }, (_, i) => <option key={i} value={i+1}>{i+1} / {data.pages}</option>)}
                </select>
                <button aria-label="下一页" disabled={data.page === data.pages} onClick={() => update({ page: data.page + 1 })}><RightOutlined /></button>
            </div>}
        </section>
        {selected && <Drawer key={selected.mode} open title={panel[selected.mode]} width="min(570px, 100vw)" onClose={close}>
            {selected.mode === 'add' ? <Editor close={close} onDone={done} /> :
                <BookPanel selected={selected} open={open} source={source} revision={version} onDone={done} close={close} />}
        </Drawer>}
        {deleting && <DeleteBook book={deleting} close={close} onDone={done} />}
    </>;
}

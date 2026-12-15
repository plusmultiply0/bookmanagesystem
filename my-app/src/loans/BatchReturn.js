import { useEffect, useRef, useState } from 'react';
import { Modal } from 'antd';
import { requestReturn } from './ReturnAction';
import './BatchReturn.css';

export default function BatchReturn({ rows, username, source, children }) {
    const [selection, select] = useState(null);
    const [open, setOpen] = useState(false);
    const [results, report] = useState(null);
    const [busy, setBusy] = useState(false);
    const lock = useRef(false);
    const alive = useRef(true);
    useEffect(() => {
        alive.current = true;
        return () => { alive.current = false; };
    }, []);
    const options = rows.filter(row => !row.issue && row.state.count > 0);
    const selected = options.filter(row => selection?.includes(row.id));

    async function apply() {
        if (lock.current || !selected.length) return;
        lock.current = true;
        setBusy(true);
        const outcomes = [];
        for (const row of selected) {
            if (!alive.current) return;
            try {
                const patch = await requestReturn(row, username);
                outcomes.push({ row, patch, text: '已提交，等待审核' });
            } catch (error) {
                const status = error.response?.status;
                outcomes.push({ row, text: error.response?.data?.msg || '未确认结果，请刷新核对' });
                if ([401, 403].includes(status)) {
                    for (const next of selected.slice(outcomes.length)) {
                        outcomes.push({ row: next, text: '登录失效，未提交' });
                    }
                    break;
                }
            }
        }
        if (!alive.current) return;
        const patches = new Map(outcomes.filter(item => item.patch).map(item => [item.row.id, item.patch]));
        source.setItems(list => list.map(row => patches.has(row.id) ? { ...row, ...patches.get(row.id) } : row));
        report(outcomes);
        select(null);
        setBusy(false);
        lock.current = false;
    }

    function close() {
        if (lock.current) return;
        if (results?.some(item => !item.patch)) source.retry();
        report(null);
        setOpen(false);
    }

    function checkbox(row) {
        if (!selection || row.issue) return null;
        return <label className="batch-pick">
            <input type="checkbox" checked={selection.includes(row.id)} disabled={!row.state.count}
                aria-label={'选择《' + row.name + '》'} onChange={event => select(event.target.checked
                    ? [...selection, row.id] : selection.filter(id => id !== row.id))} />
            {row.state.count ? '选还 1 册' : '全部待审'}
        </label>;
    }

    return <>
        {options.length > 0 && selection && <div className="batch-bar">
            <label><input type="checkbox" checked={selected.length === options.length}
                onChange={e => select(e.target.checked ? options.map(row => row.id) : [])} />全选可还书目</label>
            <span aria-live="polite">已选 {selected.length} 笔</span>
            <button className="preview-action" onClick={() => select(null)}>取消多选</button>
            <button className="preview-action primary" disabled={!selected.length}
                onClick={() => setOpen(true)}>申请归还 {selected.length} 册</button>
        </div>}
        {children({ checkbox, start: !selection && options.length > 0 &&
            <button type="button" className="preview-action" onClick={() => select([])}>批量归还</button> })}
        {open && <Modal title={results ? '申请结果' : '确认批量归还'} open centered
            onCancel={close} keyboard={!busy} maskClosable={!busy} closable={!busy}
            confirmLoading={busy} cancelButtonProps={{ disabled: busy, hidden: Boolean(results) }}
            onOk={results ? close : apply} okText={results ? '完成' : '确认批量申请'} cancelText="取消">
            {results ? <p>已提交 {results.filter(item => item.patch).length} / {results.length} 册</p>
                : <p>每笔申请归还 1 册，共 {selected.length} 册。审核通过后完成归还，超期费用请在图书违约页核对。</p>}
            <ul className="batch-list">
                {(results || selected.map(row => ({ row, text: '应还 ' + (row.shouldreturndate || '日期未知') })))
                    .map(({ row, text, patch }) => <li key={row.id}>
                        <strong>{row.name}{row.loan_id && ' · ' + row.loan_id.slice(-8)}</strong><span className={results && !patch ? 'batch-error' : ''}>{text}</span>
                    </li>)}
            </ul>
        </Modal>}
    </>;
}

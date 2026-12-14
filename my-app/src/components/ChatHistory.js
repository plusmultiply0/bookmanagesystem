import { useCallback, useEffect, useRef, useState } from 'react';
import { Button, Drawer, Spin } from 'antd';
import { HistoryOutlined, PlusOutlined } from '@ant-design/icons';
import { listChats } from '../api/chat';
import './ChatHistory.css';

function groupByDay(items) {
    const today = new Date();
    const yesterday = new Date();
    yesterday.setDate(today.getDate() - 1);
    const groups = { 今天: [], 昨天: [], 更早: [] };
    items.forEach(item => {
        const day = new Date(item.updated_at).toDateString();
        if (day === today.toDateString()) groups.今天.push(item);
        else if (day === yesterday.toDateString()) groups.昨天.push(item);
        else groups.更早.push(item);
    });
    return Object.entries(groups).filter(([, rows]) => rows.length);
}

export default function ChatHistory({ selected, revision, onSelect, onNew, busy }) {
    const [items, setItems] = useState([]);
    const [page, setPage] = useState(1);
    const [more, setMore] = useState(false);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [drawer, setDrawer] = useState(false);
    const active = useRef(null);

    const refresh = useCallback(async (number = 1) => {
        active.current?.abort();
        const controller = new AbortController();
        active.current = controller;
        setLoading(true);
        setError('');
        try {
            const data = await listChats(number, controller.signal);
            if (controller.signal.aborted) return;
            setItems(prev => {
                const all = [...(number === 1 ? [] : prev), ...data.items];
                return Array.from(new Map(all.map(item => [item.conversation_id, item])).values());
            });
            setMore(data.has_more);
            setPage(number);
        } catch (err) {
            if (controller.signal.aborted) return;
            if (['history_disabled', 'chat_disabled'].includes(err.detail)) setError('当前仅支持临时问答');
            else if (err.status === 401) setError('请重新登录后查看历史');
            else setError('暂时无法加载历史');
        } finally {
            if (!controller.signal.aborted) setLoading(false);
        }
    }, []);

    useEffect(() => {
        refresh();
        return () => active.current?.abort();
    }, [refresh, revision]);

    function choose(id) {
        setDrawer(false);
        if (id) onSelect(id);
        else onNew();
    }

    const content = (
        <nav className="chat-history" aria-label="历史对话">
            <Button icon={<PlusOutlined />} block disabled={busy} onClick={() => choose()}>新对话</Button>
            <div className="chat-history__scroll">
                {groupByDay(items).map(([label, rows]) => (
                    <section key={label}>
                        <h3>{label}</h3>
                        {rows.map(item => (
                            <div className="chat-history__row" key={item.conversation_id}
                                data-current={item.conversation_id === selected}>
                                <button type="button" className="chat-history__name" title={item.title}
                                    aria-current={item.conversation_id === selected ? 'true' : undefined}
                                    disabled={busy} onClick={() => choose(item.conversation_id)}>
                                    {item.title}
                                </button>
                            </div>
                        ))}
                    </section>
                ))}
                {loading && <Spin size="small" />}
                {!loading && !error && !items.length && <p>提问后，对话会保存在这里。</p>}
                {error && <p role="alert">{error} <Button type="link" size="small" onClick={() => refresh()}>重试</Button></p>}
                {!loading && !error && more && <Button block type="text" onClick={() => refresh(page + 1)}>加载更多对话</Button>}
            </div>
        </nav>
    );

    return (
        <>
            <aside className="chat-history__sidebar">
                <h2><HistoryOutlined /> 对话记录</h2>
                {content}
            </aside>
            <div className="chat-history__bar">
                <Button icon={<HistoryOutlined />} onClick={() => setDrawer(true)}>对话记录</Button>
                <Button type="text" disabled={busy} icon={<PlusOutlined />} onClick={() => choose()}>新对话</Button>
            </div>
            <Drawer open={drawer} placement="left" title="对话记录" width="min(320px, 88vw)"
                onClose={() => setDrawer(false)}>{content}</Drawer>
        </>
    );
}

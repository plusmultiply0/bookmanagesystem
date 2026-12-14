import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, Button, Drawer, Dropdown, Input, Modal, Spin } from 'antd';
import { DeleteOutlined, EditOutlined, HistoryOutlined, MoreOutlined, PlusOutlined } from '@ant-design/icons';
import { deleteAllChats, deleteChat, listChats, renameChat } from '../api/chat';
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

export default function ChatHistory({ selected, revision, onSelect, onNew, onRename, busy }) {
    const [items, setItems] = useState([]);
    const [page, setPage] = useState(1);
    const [more, setMore] = useState(false);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [drawer, setDrawer] = useState(false);
    const active = useRef(null);
    const mutation = useRef(null);
    const [dialog, setDialog] = useState(null);
    const [title, setTitle] = useState('');
    const [titleLimit, setTitleLimit] = useState(50);
    const [saving, setSaving] = useState(false);
    const [failure, setFailure] = useState('');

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
            setTitleLimit(data.title_max_length || 50);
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

    useEffect(() => () => mutation.current?.abort(), []);

    function manage(kind, item) {
        setDialog({ kind, item });
        setFailure('');
        setTitle(item?.title || '');
    }

    async function confirm() {
        if (!dialog || mutation.current || busy) return;
        const { kind, item } = dialog;
        if (kind === 'rename' && !title.trim()) return;
        const controller = new AbortController();
        mutation.current = controller;
        setSaving(true);
        setFailure('');
        try {
            if (kind === 'rename') {
                const updated = await renameChat(item.conversation_id, title.trim(), controller.signal);
                if (controller.signal.aborted) return;
                if (selected === updated.conversation_id) onRename(updated);
            } else {
                if (kind === 'clear') await deleteAllChats(controller.signal);
                else await deleteChat(item.conversation_id, controller.signal);
                if (controller.signal.aborted) return;
                if (kind === 'clear' || item.conversation_id === selected) onNew();
                setItems(prev => kind === 'clear' ? [] : prev.filter(row => row.conversation_id !== item.conversation_id));
            }
            setDialog(null);
            refresh();
        } catch (err) {
            if (!controller.signal.aborted) {
                setFailure(err.status === 401 ? '请重新登录后操作。' : '操作未完成，请刷新列表后重试。');
            }
        } finally {
            mutation.current = null;
            if (!controller.signal.aborted) setSaving(false);
        }
    }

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
                                <Dropdown trigger={['click']} disabled={busy} menu={{
                                    items: [
                                        { key: 'rename', label: '重命名', icon: <EditOutlined /> },
                                        { key: 'delete', label: '删除对话', danger: true, icon: <DeleteOutlined /> },
                                    ],
                                    onClick: ({ key }) => manage(key, item),
                                }}>
                                    <Button type="text" size="small" aria-label={'管理对话 ' + item.title}
                                        icon={<MoreOutlined />} disabled={busy} />
                                </Dropdown>
                            </div>
                        ))}
                    </section>
                ))}
                {loading && <Spin size="small" />}
                {!loading && !error && !items.length && <p>提问后，对话会保存在这里。</p>}
                {error && <p role="alert">{error} <Button type="link" size="small" onClick={() => refresh()}>重试</Button></p>}
                {!loading && !error && more && <Button block type="text" onClick={() => refresh(page + 1)}>加载更多对话</Button>}
            </div>
            {items.length > 0 && <Button type="text" disabled={busy} icon={<DeleteOutlined />}
                onClick={() => manage('clear')}>清空全部历史</Button>}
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
            <Modal open={!!dialog} zIndex={1200}
                title={{ rename: '重命名对话', delete: '删除对话', clear: '清空全部历史' }[dialog?.kind]}
                onCancel={() => !saving && setDialog(null)} onOk={confirm} confirmLoading={saving}
                cancelText="取消" okText={dialog?.kind === 'rename' ? '保存标题' : '确认删除'}
                okButtonProps={{ danger: dialog?.kind !== 'rename', disabled: busy || (dialog?.kind === 'rename' && !title.trim()) }}>
                {dialog?.kind === 'rename' ? (
                    <Input aria-label="对话标题" value={title} maxLength={titleLimit} showCount
                        onChange={event => setTitle(event.target.value)}
                        onPressEnter={event => { if (!event.nativeEvent.isComposing) confirm(); }} />
                ) : dialog?.kind === 'delete' ? (
                    <p>将永久删除「{dialog.item.title}」及其中的所有问答。此操作无法撤销。</p>
                ) : <p>将永久删除当前账号的全部对话，包括尚未加载的历史记录。此操作无法撤销。</p>}
                {failure && <Alert type="error" message={failure} />}
            </Modal>
        </>
    );
}

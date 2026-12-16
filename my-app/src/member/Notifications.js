import { useEffect, useState } from 'react';
import { Badge, Drawer, Pagination, message } from 'antd';
import { BellOutlined } from '@ant-design/icons';
import { Link } from 'react-router-dom';
import { memberApi } from '../api/session';

export default function Notifications() {
    const [open, show] = useState(false);
    const [page, go] = useState(1);
    const [data, set] = useState({});
    const [error, fail] = useState(false);
    const [revision, reload] = useState(0);
    const token = localStorage.getItem('loggedToken');
    useEffect(() => {
        if (!token && !open) return;
        const controller = new AbortController();
        const { signal } = controller;
        fail(false);
        set(old => ({ unread: old.unread }));
        memberApi.get('/api/notifications?' + (open ? 'page=' + page : 'count=1'), { signal })
            .then(({ data }) => { if (!signal.aborted) set(data); })
            .catch(() => { if (!signal.aborted) fail(true); });
        return () => controller.abort();
    }, [token, open, page, revision]);
    async function mark(body) {
        try {
            await memberApi.post('/api/notifications/read', { source: 'live', ...body });
            reload(n => n + 1);
        } catch { message.error('更新失败，请重试'); }
    }
    return <>
        <button className="reader-bell" aria-label={'站内通知，' + (data.unread || 0) + ' 条未读'} title="站内通知"
            onClick={() => { go(1); show(true); }}>
            <Badge count={data.unread} size="small" color="#b54e38"><BellOutlined /></Badge>
        </button>
        {open && <Drawer title="站内通知" open width="min(440px, 100vw)" onClose={() => show(false)}
            extra={<button className="notice-link" disabled={!data.unread} onClick={() => mark({ all: true })}>全部标为已读</button>}>
            {error ? <p role="alert">通知加载失败 <button className="notice-link" onClick={() => reload(n => n+1)}>重试</button></p> :
                !data.items ? <p>正在加载…</p> : !data.items.length ? <p>暂时没有站内通知</p> :
                    data.items.map(item => <article className="reader-notice" key={item.id}>
                        <strong>{!item.read && <Badge color="#b54e38" />} 归还提醒</strong>
                        <small>{item.created_at.replace('T', ' ').slice(0, 16)}</small>
                        <p>《{item.name}》应于 {item.due} 归还，发送提醒时已逾期 {item.days} 天。请尽快归还，如已办理请忽略。</p>
                        <Link className="notice-link" to="/home/borrowList" onClick={() => show(false)}>查看我的借阅</Link>
                        {!item.read && <button className="notice-link" onClick={() => mark({ id: item.id })}>标为已读</button>}
                    </article>)}
            <Pagination current={data.page || page} total={data.total || 0} hideOnSinglePage showSizeChanger={false} onChange={go} />
        </Drawer>}
    </>;
}

import { useEffect, useMemo, useRef, useState } from 'react';
import { HeartFilled, HeartOutlined, LoadingOutlined } from '@ant-design/icons';
import { getReaderCollections, setCollection } from '../api/books';
import useReaderList from './useReaderList';
import './Collections.css';

export function useCollections(username, message, onShelf) {
    const { items, failed, retry, setItems } = useReaderList(getReaderCollections, username);
    const saved = useMemo(() => new Set(items?.map(item => item.isbn)), [items]);
    const pending = useRef(new Set());
    const [busy, setBusy] = useState(new Set());
    const [revision, setRevision] = useState(0);

    // 馆藏页新增收藏后只知道 ISBN。进入书架时重新读取完整书目与服务端收藏日期。
    const partial = items?.some(item => item.partial);
    useEffect(() => {
        if (onShelf && partial && !busy.size) retry();
    }, [onShelf, partial, busy, retry]);

    async function toggle(isbn) {
        if (!items || !isbn || pending.current.has(isbn)) return;
        const collected = saved.has(isbn);
        pending.current.add(isbn);
        setBusy(new Set(pending.current));
        try {
            await setCollection(username, isbn, collected);
            setItems(list => collected ? list.filter(item => item.isbn !== isbn) : [...list, { isbn, partial: true }]);
            setRevision(value => value + 1);
            message.success(collected ? '已取消收藏' : '已加入我的收藏');
        } catch {
            message.error('收藏状态更新失败，请重试');
        } finally {
            pending.current.delete(isbn);
            setBusy(new Set(pending.current));
        }
    }

    return { items: partial ? null : items, saved, busy, toggle, failed, retry, ready: items !== null, revision };
}

export function SaveButton({ book, collections }) {
    const { saved, busy, toggle, ready } = collections;
    const { isbn } = book;
    const active = saved.has(isbn);
    const loading = busy.has(isbn);
    const label = active ? '取消收藏' : '收藏';
    return (
        <button type="button" className="save-book" aria-pressed={active} aria-busy={loading}
            disabled={!ready || !isbn || loading} onClick={() => toggle(isbn)}
            title={!isbn ? '缺少 ISBN，暂不能收藏' : label} aria-label={label}>
            {loading ? <LoadingOutlined /> : active ? <HeartFilled /> : <HeartOutlined />}
        </button>
    );
}

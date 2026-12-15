import { useEffect, useMemo, useRef, useState } from 'react';
import { HeartFilled, HeartOutlined, LoadingOutlined } from '@ant-design/icons';
import { getReaderCollections, removeCollections, setCollection } from '../api/books';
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

    async function update(isbns, request, apply, success) {
        if (!items || !isbns.length || isbns.some(id => !id || pending.current.has(id))) return false;
        isbns.forEach(id => pending.current.add(id));
        setBusy(new Set(pending.current));
        try {
            const { data } = await request();
            setItems(apply);
            setRevision(value => value + 1);
            success(data);
            return true;
        } catch (error) {
            message.error(error.response?.data?.msg || '收藏状态更新失败，请重试');
            return false;
        } finally {
            isbns.forEach(id => pending.current.delete(id));
            setBusy(new Set(pending.current));
        }
    }

    function remove(isbns, batch = true) {
        const ids = new Set(isbns);
        return update(isbns,
            () => batch ? removeCollections(username, isbns) : setCollection(username, isbns[0], true),
            list => list.filter(book => !ids.has(book.isbn)),
            () => message.success(batch ? '已取消 ' + ids.size + ' 本收藏' : '已取消收藏'));
    }

    function toggle(isbn) {
        if (saved.has(isbn)) return remove([isbn], false);
        return update([isbn], () => setCollection(username, isbn, false),
            list => [...list, { isbn, partial: true }], () => message.success('已加入我的收藏'));
    }

    return { items: partial ? null : items, saved, busy, toggle, remove, failed, retry, ready: items !== null, revision };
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

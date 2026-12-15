import { useRef, useState } from 'react';
import { memberApi } from '../api/session';

// 跨筛选和排序保留本页的点赞状态。现有接口只返回总数。
export default function useBoardActions(setComments, notice, onChanged) {
    const pending = useRef(new Set());
    const [busy, setBusy] = useState(new Set());
    const [likes, setLikes] = useState(new Set());

    async function run(id, url, data, update) {
        if (pending.current.has(id)) return false;
        pending.current.add(id);
        setBusy(new Set(pending.current));
        try {
            await memberApi.post(url, data);
            setComments(list => update
                ? list.map(item => item.id === id ? update(item) : item)
                : list.filter(item => item.id !== id));
            onChanged();
            return true;
        } catch (error) {
            const status = error.response?.status;
            if (status !== 401) notice.error(status === 403 ? '当前账号无权执行此操作' : '操作失败，请稍后重试');
            return false;
        } finally {
            pending.current.delete(id);
            setBusy(new Set(pending.current));
        }
    }

    async function like(id) {
        const liked = likes.has(id);
        const ok = await run(id, '/mbcommentlike', { id, type: liked ? 'unlike' : 'like' }, item => ({
            ...item, likeNum: Math.max(0, Number(item.likeNum) + (liked ? -1 : 1)),
        }));
        if (ok) setLikes(current => {
            const next = new Set(current);
            if (liked) next.delete(id);
            else next.add(id);
            return next;
        });
    }

    function pin(post) {
        const settop = Number(post.settop) === 1 ? 0 : 1;
        return run(post.id, '/settopmbcomment', {
            id: post.id, fromId: post.fromId, createTime: String(post.createTime), settop,
        }, item => ({ ...item, settop }));
    }

    function remove(post, reply) {
        const item = reply || post;
        return run(post.id, '/deletembcomment', {
            type: reply ? 'child' : 'parent', id: item.id, fromId: item.fromId, createTime: String(item.createTime),
        }, reply ? current => ({ ...current, child: current.child.filter(r => r.id !== reply.id) }) : null);
    }

    return { busy, likes, like, pin, remove };
}

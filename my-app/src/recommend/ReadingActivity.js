import { createContext, useEffect, useRef } from 'react';
import { baseURL } from '../api/base';

export const ReadingActivity = createContext(null);

function identifier() {
    const bytes = window.crypto.getRandomValues(new Uint8Array(16));
    return Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
}

function report(username, session, source, action, ids) {
    try {
        const token = localStorage.getItem('loggedToken');
        if (!token || localStorage.getItem('loggedUser') !== username ||
            localStorage.getItem('admin') === 'true') return;
        // 采集失败不阻断阅读，也不触发账户请求的自动退出逻辑。
        fetch(baseURL + '/api/recommendations/events', {
            method: 'POST',
            headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
            body: JSON.stringify({
                action, source, book_ids: ids, event_id: identifier(), session_id: session,
            }),
        }).catch(() => {});
    } catch {
        // 浏览器禁用存储或随机数时跳过采集。
    }
}

// 一次成功响应一个会话。翻页、筛选可以产生新曝光，切换视图和实时库存刷新不重复计数。
export function useReadingActivity(username, result, source, books) {
    const last = useRef(null);
    const page = JSON.stringify((books || []).map(b => b.key));
    useEffect(() => {
        if (!username || !result || !window.crypto?.getRandomValues) return;
        if (last.current?.result !== result || last.current?.username !== username) {
            last.current = { result, username, session: identifier() };
            if (['keyword', 'semantic', 'hybrid'].includes(source)) {
                report(username, last.current.session, source, 'search', []);
            }
        }
        if (last.current.page === page) return;
        last.current.page = page;
        const ids = JSON.parse(page);
        if (ids.length) report(username, last.current.session, source, 'impression', ids);
    }, [username, result, source, page]);

    return id => {
        const current = last.current;
        if (username && result && current?.result === result && current.username === username) {
            report(username, current.session, source, 'view', [id]);
        }
    };
}

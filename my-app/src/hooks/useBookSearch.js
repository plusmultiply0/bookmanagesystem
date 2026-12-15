import { useEffect, useRef, useState } from 'react';
import { getBooks, searchBooks, semanticSearchBooks, hybridSearchBooks } from '../api/books';

function isRanked(mode) {
    return mode === 'semantic' || mode === 'hybrid';
}

function errorMessage(error, mode) {
    if (error.code === 'ECONNABORTED') return '搜索超时，请稍后重试。';
    switch (error.response?.status) {
        case 422:
            return isRanked(mode) ? '请用 1 至 200 个字符描述你想读的书。' : '请检查搜索条件，关键词最多输入 100 个字符。';
        case 503:
            if (mode === 'hybrid') return '混合检索暂时不可用，请重试或切换到关键词搜索。';
            return mode === 'semantic' ? '语义搜索暂时不可用，请重试或切换到关键词搜索。' : '图书服务暂时不可用，请稍后重试。';
        case undefined:
            return '无法连接服务器，请检查网络后重试。';
        default:
            return '加载图书失败，请稍后重试。';
    }
}

export default function useBookSearch({ keyword = '', mode = 'keyword' } = {}) {
    const allBooks = useRef(null);
    const [books, setBooks] = useState([]);
    const [completed, setCompleted] = useState(null);
    const [query, setQuery] = useState({ keyword, field: 'name', mode, immediate: true });
    const [composing, setComposing] = useState(false);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [current, setCurrent] = useState(1);
    const [pageSize, setPageSize] = useState(10);

    useEffect(() => {
        const { keyword, field, immediate, mode } = query;
        const q = keyword.trim();
        const ranked = isRanked(mode) && Boolean(q);
        setError('');
        setLoading(false);
        // 编辑自然语言查询时只取消上一次请求，点击搜索或按回车才启动推理。
        if (mode === 'qa' || composing || (ranked && !immediate)) return;

        if (!q && allBooks.current !== null) {
            setBooks(allBooks.current);
            setCompleted(query);
            setCurrent(1);
            return;
        }

        const controller = new AbortController();
        const { signal } = controller;
        async function load() {
            setLoading(true);
            try {
                let response;
                if (!q) response = await getBooks(signal);
                else if (mode === 'hybrid') response = await hybridSearchBooks(q, signal);
                else if (mode === 'semantic') response = await semanticSearchBooks(q, signal);
                else response = await searchBooks(q, field, signal);
                if (signal.aborted) return;
                const { data } = response;
                if (!q) allBooks.current = data;
                setBooks(data);
                setCompleted(query);
                setCurrent(1);
            } catch (error) {
                if (signal.aborted) return;
                setBooks([]);
                setError(errorMessage(error, q ? mode : 'keyword'));
            } finally {
                if (!signal.aborted) setLoading(false);
            }
        }

        let timer;
        if (q && !immediate) {
            timer = setTimeout(load, 300);
        } else {
            load();
        }
        // 查询条件变化或页面卸载时，同时取消防抖任务和已发出的请求。
        return () => {
            clearTimeout(timer);
            controller.abort();
        };
    }, [query, composing]);

    function handleChange(event) {
        setQuery({ ...query, keyword: event.target.value, immediate: false });
    }

    function handleSearch(value) {
        if (composing || (loading && value === query.keyword)) return;
        setQuery({ ...query, keyword: value, immediate: true });
    }

    function handleFieldChange(field) {
        setQuery({ ...query, field, immediate: true });
    }

    function handleModeChange(mode) {
        setComposing(false);
        setCurrent(1);
        setQuery({ ...query, mode, keyword: '', immediate: true });
    }

    function handlePageChange(page, size = pageSize) {
        const start = (current - 1) * pageSize;
        setCurrent(size === pageSize ? page : Math.floor(start / size) + 1);
        setPageSize(size);
    }

    function handleCompositionEnd(event) {
        setComposing(false);
        handleChange(event);
    }

    return {
        books,
        completed: !composing && completed === query ? completed : null,
        mode: query.mode,
        awaitingSubmit: isRanked(query.mode) && !query.immediate && Boolean(query.keyword.trim()),
        keyword: query.keyword,
        field: query.field,
        loading,
        error,
        current,
        pageSize,
        handleChange,
        handleSearch,
        handleFieldChange,
        handleModeChange,
        handlePageChange,
        handleCompositionStart: () => setComposing(true),
        handleCompositionEnd,
        retry: () => handleSearch(query.keyword),
    };
}

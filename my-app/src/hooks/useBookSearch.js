import { useEffect, useRef, useState } from 'react';
import { getBooks, searchBooks } from '../api/books';

function errorMessage(error) {
    switch (error.response?.status) {
        case 422:
            return '请检查搜索条件，关键词最多输入 100 个字符。';
        case 503:
            return '图书服务暂时不可用，请稍后重试。';
        case undefined:
            return '无法连接服务器，请检查网络后重试。';
        default:
            return '加载图书失败，请稍后重试。';
    }
}

export default function useBookSearch() {
    const allBooks = useRef(null);
    const [books, setBooks] = useState([]);
    const [query, setQuery] = useState({ keyword: '', field: 'name', immediate: true });
    const [composing, setComposing] = useState(false);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [current, setCurrent] = useState(1);
    const [pageSize, setPageSize] = useState(10);

    useEffect(() => {
        const { keyword, field, immediate } = query;
        const q = keyword.trim();
        setError('');
        setLoading(false);
        if (composing) return;

        if (!q && allBooks.current !== null) {
            setBooks(allBooks.current);
            setCurrent(1);
            return;
        }

        const controller = new AbortController();
        const { signal } = controller;
        async function load() {
            setLoading(true);
            try {
                const { data } = q ? await searchBooks(q, field, signal) : await getBooks(signal);
                if (signal.aborted) return;
                if (!q) allBooks.current = data;
                setBooks(data);
                setCurrent(1);
            } catch (error) {
                if (signal.aborted) return;
                setBooks([]);
                setError(errorMessage(error));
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
        setQuery({ keyword: event.target.value, field: query.field, immediate: false });
    }

    function handleSearch(value) {
        if (composing || (loading && value === query.keyword)) return;
        setQuery({ keyword: value, field: query.field, immediate: true });
    }

    function handleFieldChange(field) {
        setQuery({ keyword: query.keyword, field, immediate: true });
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
        keyword: query.keyword,
        field: query.field,
        loading,
        error,
        current,
        pageSize,
        handleChange,
        handleSearch,
        handleFieldChange,
        handlePageChange,
        handleCompositionStart: () => setComposing(true),
        handleCompositionEnd,
        retry: () => handleSearch(query.keyword),
    };
}

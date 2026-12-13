import { useEffect, useRef, useState } from 'react';
import { askBooks } from '../api/books';

function requestError(error) {
    if (error.code === 'ECONNABORTED') return '问答超时，请稍后重试。';
    switch (error.response?.status) {
        case 422: return '请输入 1 至 500 个字符的问题。';
        case 429: return '提问较频繁，请稍后再试。';
        case 503: return '馆藏检索暂时不可用，请稍后重试或使用关键词搜索。';
        default: return '暂时无法获取回答，请检查网络后重试。';
    }
}

export default function useBookQA() {
    const [question, setQuestion] = useState('');
    const [result, setResult] = useState(null);
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);
    const active = useRef(null);

    useEffect(() => () => active.current?.abort(), []);

    function clear() {
        active.current?.abort();
        active.current = null;
        setQuestion('');
        setLoading(false);
        setError('');
        setResult(null);
    }

    async function submit() {
        const text = question.trim();
        if (!text || text.length > 500 || active.current) return;
        const controller = new AbortController();
        active.current = controller;
        setLoading(true);
        setError('');
        setResult(null);
        try {
            const { data } = await askBooks(text, controller.signal);
            if (!controller.signal.aborted) setResult(data);
        } catch (err) {
            if (!controller.signal.aborted) setError(requestError(err));
        } finally {
            if (!controller.signal.aborted) {
                active.current = null;
                setLoading(false);
            }
        }
    }

    return { question, setQuestion, submit, clear, loading, error, result };
}

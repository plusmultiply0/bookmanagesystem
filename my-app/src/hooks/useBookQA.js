import { useCallback, useEffect, useRef, useState } from 'react';
import { currentChat, deleteChat, loadChat, saveChat, streamQuestion } from '../api/chat';

function requestError(error) {
    if (error.chatError) return error.chatError;
    if (error.code === 'ECONNABORTED') return '问答超时，请稍后重试。';
    switch (error.status || error.response?.status) {
        case 401: return '身份已失效，请重新登录或新建访客对话。';
        case 404: return '对话已过期，请新建对话。';
        case 409: return error.detail || '对话正在生成或已更新，请稍后刷新。';
        case 422: return '请输入 1 至 500 个字符的问题。';
        case 429: return '提问较频繁，请稍后再试。';
        case 503: return '馆藏检索暂时不可用，请稍后重试或使用关键词搜索。';
        default: return '暂时无法获取回答，请检查网络后重试。';
    }
}

export default function useBookQA() {
    const [question, setQuestion] = useState('');
    const [turns, setTurns] = useState([]);
    const [draft, setDraft] = useState(null);
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);
    const [restoring, setRestoring] = useState(false);
    const [conversation, setConversation] = useState(null);
    const [before, setBefore] = useState(null);
    const [revision, setRevision] = useState(0);
    const [accountEpoch, setAccountEpoch] = useState(0);
    const active = useRef(null);

    const open = useCallback(async (id, cursor, version) => {
        active.current?.abort();
        const controller = new AbortController();
        active.current = controller;
        setRestoring(true);
        setError('');
        try {
            const page = await loadChat(id, controller.signal, cursor);
            if (controller.signal.aborted) return;
            if (cursor && page.version !== version) {
                setError('对话已更新，请重新打开后查看更早的问答。');
                return;
            }
            if (!cursor) {
                setQuestion('');
                setDraft(null);
                saveChat(id);
                setConversation({ conversation_id: id, title: page.title, version: page.version });
            }
            setTurns(prev => cursor ? [...page.turns, ...prev] : page.turns);
            setBefore(page.next_before);
        } catch (err) {
            if (controller.signal.aborted) return;
            if (currentChat() === id && ([401, 404].includes(err.status) || err.detail === 'chat_disabled')) {
                saveChat(null);
                setConversation(null);
                setTurns([]);
                setDraft(null);
                setBefore(null);
            }
            if (err.detail !== 'chat_disabled') setError(requestError(err));
        } finally {
            if (!controller.signal.aborted) {
                active.current = null;
                setRestoring(false);
            }
        }
    }, []);

    useEffect(() => {
        const id = currentChat();
        if (id) open(id);
        function onAccountChange(event) {
            if (event.key !== 'loggedToken' && event.key !== null) return;
            active.current?.abort();
            active.current = null;
            saveChat(null);
            setConversation(null);
            setBefore(null);
            setRevision(value => value + 1);
            setAccountEpoch(value => value + 1);
            setTurns([]);
            setDraft(null);
            setError('');
            setQuestion('');
            setLoading(false);
            setRestoring(false);
        }
        window.addEventListener('storage', onAccountChange);
        return () => {
            window.removeEventListener('storage', onAccountChange);
            active.current?.abort();
        };
    }, [open]);

    function stop() {
        active.current?.abort();
        active.current = null;
        setLoading(false);
        setRestoring(false);
        setDraft(prev => prev && { ...prev, status: '已停止生成，本轮未保存。' });
    }

    function clear(removeHistory = true) {
        stop();
        const id = currentChat();
        if (removeHistory && id) {
            deleteChat(id).catch(err => {
                if (err.status !== 404 && !currentChat()) setError('已清空页面，服务器历史未能删除，将在会话过期后清除。');
            });
        }
        saveChat(null);
        setConversation(null);
        setBefore(null);
        setTurns([]);
        setDraft(null);
        setQuestion('');
        setError('');
    }

    async function send(text, regenerateId) {
        if (!text || text.length > 500 || active.current) return;
        const controller = new AbortController();
        active.current = controller;
        const payload = { question: text };
        const id = conversation?.conversation_id;
        if (id) payload.conversation_id = id;
        if (conversation?.version != null) payload.conversation_version = conversation.version;
        if (regenerateId) payload.regenerate_id = regenerateId;
        let pending = { question: text, answer: '', sources: [], status: '正在连接馆藏', regenerateId };
        let start;
        setDraft(pending);
        setLoading(true);
        setError('');
        if (!regenerateId) setQuestion('');
        try {
            await streamQuestion(payload, controller.signal, (type, data) => {
                if (controller.signal.aborted) return;
                if (type === 'start') start = data;
                if (type === 'status') pending = { ...pending, status: data.text };
                if (type === 'sources') pending = { ...pending, sources: data.books };
                if (type === 'delta') pending = { ...pending, answer: pending.answer + data.text };
                if (type === 'fallback') pending = { ...pending, fallback: true, status: data.text };
                if (type === 'single') {
                    saveChat(null);
                    setConversation(null);
                    setBefore(null);
                    setTurns([{ ...data, question: text, single: true }]);
                    setDraft(null);
                    return;
                }
                if (type === 'done') {
                    if (!start || start.request_id !== data.request_id) throw new Error('invalid stream');
                    saveChat(start.conversation_id, start.guest_token);
                    setConversation(data.conversation || { conversation_id: start.conversation_id });
                    if (data.conversation) setRevision(value => value + 1);
                    const turn = { ...pending, request_id: data.request_id, fallback: data.fallback, status: '' };
                    setTurns(prev => {
                        const next = [...(regenerateId ? prev.slice(0, -1) : prev), turn];
                        return data.conversation ? next : next.slice(-start.max_rounds);
                    });
                    setDraft(null);
                    return;
                }
                setDraft(pending);
            });
        } catch (err) {
            if (!controller.signal.aborted) {
                setDraft({ ...pending, status: '' });
                setError(requestError(err));
            }
        } finally {
            if (!controller.signal.aborted) {
                active.current = null;
                setLoading(false);
            }
        }
    }

    const last = turns[turns.length - 1];
    return {
        question, setQuestion, turns, draft, loading, restoring, error, stop, clear,
        conversation, revision, accountEpoch, open, before,
        renamed: updated => {
            if (updated.version === conversation?.version + 1) setConversation(updated);
            else open(updated.conversation_id);
        },
        older: () => open(conversation.conversation_id, before, conversation.version),
        submit: () => send(question.trim()),
        retry: () => send(draft.question, draft.regenerateId),
        regenerate: () => send(last.question, last.request_id),
    };
}

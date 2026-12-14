import { useEffect, useRef } from 'react';
import { Alert, Button, Input, Space, Spin } from 'antd';
import { BookOutlined, PlusOutlined, ReloadOutlined, SendOutlined, StopOutlined } from '@ant-design/icons';
import useBookQA from '../hooks/useBookQA';
import ChatMessage from './ChatMessage';
import ChatHistory from './ChatHistory';
import './BookQA.css';

const examples = ['推荐几本日本推理小说', '《三体Ⅱ》还有库存吗？', '想了解明朝历史，读什么好？'];

export default function BookQA({ renderActions, cover }) {
    const {
        question, setQuestion, submit, stop, clear, retry, regenerate,
        loading, restoring, error, turns, draft, conversation, revision, accountEpoch, open, before, older, renamed,
    } = useBookQA();
    const input = useRef(null);
    const thread = useRef(null);
    const follow = useRef(true);
    const previousHeight = useRef(0);
    const account = localStorage.getItem('loggedToken');
    const empty = !turns.length && !draft;
    const busy = loading || restoring;

    useEffect(() => {
        const area = thread.current;
        if (area && previousHeight.current) {
            area.scrollTop += area.scrollHeight - previousHeight.current;
            previousHeight.current = 0;
        } else if (area && follow.current) area.scrollTop = area.scrollHeight;
    }, [turns, draft, error]);

    function send() {
        follow.current = true;
        submit();
    }

    function handleEnter(event) {
        if (event.shiftKey || event.nativeEvent.isComposing || event.keyCode === 229) return;
        event.preventDefault();
        send();
    }

    return (
        <section className={'book-qa' + (account ? ' book-qa--account' : '')} aria-label="智能图书问答">
            {account && <ChatHistory key={accountEpoch} selected={conversation?.conversation_id}
                revision={revision} busy={busy} onNew={() => clear(false)} onRename={renamed}
                onSelect={id => { follow.current = true; open(id); }} />}
            <div className="book-qa__desk">
                <header>
                    <h2><BookOutlined /> {conversation?.title || (empty ? '今天想读点什么？' : '馆藏问答')}</h2>
                    {!account && (!empty || error || restoring) && <Space size={2}>
                        <Button type="text" icon={<PlusOutlined />} onClick={() => clear(false)}>新对话</Button>
                        <Button type="text" onClick={() => clear()}>清空历史</Button>
                    </Space>}
                </header>
                <p>{account ? '账号历史可在重新登录后查看。' : '访客对话仅临时保存。'}云端模式会发送问题、相关主题和候选书目，请勿填写个人信息。</p>
                {restoring && <Spin size="small" />}
                {(!empty || error) && (
                    <div className="book-qa__thread" ref={thread} role="log" aria-label="问答记录"
                        onScroll={({ currentTarget: area }) => {
                            follow.current = area.scrollHeight - area.scrollTop - area.clientHeight < 48;
                        }}>
                        {before && <Button type="link" block disabled={busy} onClick={() => {
                            follow.current = false;
                            previousHeight.current = thread.current.scrollHeight;
                            older();
                        }}>查看更早的问答</Button>}
                        {turns.map(turn => (
                            <ChatMessage cover={cover} key={turn.request_id || 'single'} turn={turn} renderActions={renderActions} />
                        ))}
                        {draft && <ChatMessage cover={cover} turn={draft} renderActions={renderActions} generating={loading} />}
                        {error && <Alert type="error" showIcon message={error} />}
                        {!busy && draft && <Button onClick={retry} size="small" icon={<ReloadOutlined />}>重试</Button>}
                        {!busy && !draft && turns.length > 0 && !turns[0].single && (
                            <Button type="text" onClick={regenerate} icon={<ReloadOutlined />}>重新生成</Button>
                        )}
                    </div>
                )}
                <div className="book-qa__input">
                    <Input.TextArea
                        ref={input}
                        aria-label="图书问题"
                        value={question}
                        maxLength={500}
                        rows={empty ? 3 : 2}
                        placeholder={empty ? '输入问题，按回车发送，Shift + 回车换行' : '继续提问，例如“第二本还有库存吗？”'}
                        onChange={event => setQuestion(event.target.value)}
                        onPressEnter={handleEnter}
                        disabled={busy}
                        bordered={false}
                    />
                    <div className="book-qa__tools">
                        <span>{question.length} / 500</span>
                        {loading ? (
                            <Button icon={<StopOutlined />} onClick={stop}>停止生成</Button>
                        ) : (
                            <Button type="primary" icon={<SendOutlined />} onClick={send}
                                disabled={busy || !question.trim()}>发送</Button>
                        )}
                    </div>
                </div>
                {empty && !busy && (
                    <Space wrap size={[8, 6]} className="book-qa__examples">
                        {examples.map(text => (
                            <Button key={text} shape="round" onClick={() => {
                                setQuestion(text);
                                input.current?.focus();
                            }}>{text}</Button>
                        ))}
                    </Space>
                )}
            </div>
        </section>
    );
}

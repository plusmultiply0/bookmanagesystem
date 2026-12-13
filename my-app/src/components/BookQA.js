import { useRef } from 'react';
import { Alert, Button, Input, Space, Spin } from 'antd';
import { BookOutlined, SendOutlined } from '@ant-design/icons';
import useBookQA from '../hooks/useBookQA';
import './BookQA.css';

const examples = ['推荐几本日本推理小说', '《三体Ⅱ》还有库存吗？', '想了解明朝历史，读什么好？'];

export default function BookQA({ renderActions }) {
    const { question, setQuestion, submit, clear, loading, error, result } = useBookQA();
    const input = useRef(null);

    function edit(value) {
        if (result || error) clear();
        setQuestion(value);
    }

    function handleEnter(event) {
        if (event.shiftKey || event.nativeEvent.isComposing || event.keyCode === 229) return;
        event.preventDefault();
        submit();
    }

    return (
        <section className="book-qa" aria-label="智能图书问答">
            <div className="book-qa__desk">
                <h2><BookOutlined /> 今天想读点什么？</h2>
                <p>查库存、找新书，或说说你的阅读偏好。启用云端模型后，问题和相关书目会发送给模型服务，请勿填写个人信息。</p>
                <div className="book-qa__input">
                    <Input.TextArea
                        ref={input}
                        aria-label="图书问题"
                        value={question}
                        maxLength={500}
                        autoSize={{ minRows: 2, maxRows: 6 }}
                        placeholder="输入问题，按回车发送，Shift + 回车换行"
                        onChange={event => edit(event.target.value)}
                        onPressEnter={handleEnter}
                        disabled={loading}
                        bordered={false}
                    />
                    <div className="book-qa__tools">
                        <span>{question.length} / 500</span>
                        <Button type="text" onClick={clear} disabled={!question && !loading}>
                            {loading ? '取消' : '清空'}
                        </Button>
                        <Button type="primary" icon={<SendOutlined />} onClick={submit}
                            loading={loading} disabled={!question.trim()}>发送</Button>
                    </div>
                </div>
                {!result && !error && !loading && (
                    <Space wrap size={[8, 6]} className="book-qa__examples">
                        {examples.map(text => (
                            <Button key={text} shape="round" onClick={() => {
                                edit(text);
                                input.current?.focus();
                            }}>{text}</Button>
                        ))}
                    </Space>
                )}
            </div>
            <div aria-live="polite" aria-busy={loading}>
                {loading && <p className="book-qa__loading"><Spin size="small" /> 正在查找馆藏并整理回答…</p>}
                {error && <Alert type="error" showIcon message={error}
                    action={<Button onClick={submit} size="small">重试</Button>} />}
                {result && (
                    <article className="book-qa__answer">
                        <h3>{result.fallback ? '本地检索结果' : '馆藏回答'}</h3>
                        <p>{result.answer}</p>
                        {result.sources.length > 0 && <h3>相关馆藏 · {result.sources.length}</h3>}
                        <ol className="book-qa__sources">
                            {result.sources.map((book, index) => (
                                <li key={book.key}>
                                    <div className="book-qa__cover">
                                        {book.isbn && <img alt={book.name || '图书封面'}
                                            src={`http://127.0.0.1:5000/images/${encodeURIComponent(book.isbn)}.jpg`}
                                            onError={event => { event.currentTarget.hidden = true; }} />}
                                    </div>
                                    <div className="book-qa__meta">
                                        <h4>[{index + 1}] {book.name || '未命名'}</h4>
                                        <span>{[book.author, book.type].filter(Boolean).join(' · ')}</span>
                                        <p>{book.number == null ? '库存未知' : `库存 ${book.number} 本`}</p>
                                    </div>
                                    <Space wrap size={6}>{renderActions(book, false)}</Space>
                                </li>
                            ))}
                        </ol>
                    </article>
                )}
            </div>
        </section>
    );
}

import { Space, Spin } from 'antd';
import useBookStock from '../hooks/useBookStock';

export default function ChatMessage({ turn, renderActions, generating, cover: Cover }) {
    const sources = useBookStock(turn.sources);
    return (
        <article className="book-qa__answer">
            <p className="book-qa__question">{turn.question}</p>
            <h3>{turn.fallback ? '本地检索结果' : '馆藏回答'}{turn.single && ' · 单轮模式'}</h3>
            {turn.answer && <p className="book-qa__text">{turn.answer}</p>}
            {turn.status && <div className="book-qa__status" role="status">
                {generating && <Spin size="small" />} {turn.status}
            </div>}
            {sources.length > 0 && <h3>相关馆藏 · {sources.length}</h3>}
            <ol className="book-qa__sources">
                {sources.map((book, index) => (
                    <li key={book.key}>
                        <div className="book-qa__cover">
                            {Cover ? <Cover book={book} /> : book.isbn && <img alt={book.name || '图书封面'}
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
    );
}

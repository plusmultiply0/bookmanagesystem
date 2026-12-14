import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { FireOutlined, HeartOutlined, ReadOutlined } from '@ant-design/icons';
import { getPopularBooks, getCollectedBooks, getNewBooks } from './api/books';
import PreviewHero from './preview/PreviewHero';
import RankHighlights from './preview/RankHighlights';
import BookItem from './preview/BookItem';
import { previewActions } from './preview/GuestActions';
import './preview/Rankings.css';

const boards = [
    { id: 'borrow', label: '热门借阅榜', metric: '借阅', icon: FireOutlined, load: getPopularBooks },
    { id: 'collect', label: '热门收藏榜', metric: '收藏', icon: HeartOutlined, load: getCollectedBooks },
    { id: 'new', label: '新书速递', icon: ReadOutlined, load: getNewBooks },
];

function Board({ board }) {
    const [books, setBooks] = useState(null);
    const [failed, setFailed] = useState(false);
    const [attempt, setAttempt] = useState(0);
    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        setFailed(false);
        board.load(signal).then(({ data }) => {
            if (!Array.isArray(data)) throw new Error();
            if (!signal.aborted) setBooks(data);
        }).catch(() => {
            if (!signal.aborted) setFailed(true);
        });
        return () => controller.abort();
    }, [board, attempt]);

    if (failed) return <button onClick={() => setAttempt(n => n + 1)}>暂时无法加载，点击重试</button>;
    if (!books) return <p role="status">正在加载{board.label}…</p>;
    if (!books.length) return <p role="status">暂无{board.label}数据</p>;
    const rest = board.metric ? books.slice(3, 10) : books;
    return (
        <>
            {board.metric && <RankHighlights books={books.slice(0, 3)} metric={board.metric} />}
            <div className="catalog-rows">
                {rest.map(book => <BookItem key={book.key} book={book} compact actions={previewActions(book)} />)}
            </div>
        </>
    );
}

export function PreviewHotRanking() {
    const [params] = useSearchParams();
    const current = boards.find(board => board.id === params.get('tab')) || boards[0];
    return (
        <>
            <PreviewHero ranking />
            <div className="library-width preview-content">
                <nav className="ranking-tabs" aria-label="榜单分类">
                    {boards.map(({ id, label, icon: Icon }) => (
                        <Link key={id} to={'?tab=' + id} aria-current={current.id === id ? 'page' : undefined}>
                            <Icon aria-hidden="true" />{label}
                        </Link>
                    ))}
                </nav>
                <section aria-label={current.label}>
                    <Board key={current.id} board={current} />
                </section>
            </div>
        </>
    );
}

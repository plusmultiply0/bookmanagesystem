import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { FireOutlined, HeartOutlined, ReadOutlined } from '@ant-design/icons';
import { getPopularBooks, getCollectedBooks, getNewBooks } from '../api/books';
import ResultState from './ResultState';
import useBookStock from '../hooks/useBookStock';
import PreviewHero from './PreviewHero';
import RankedBooks from './RankHighlights';
import { Availability, BookCover } from './BookItem';
import './Rankings.css';

const boards = [
    { id: 'borrow', label: '热门借阅榜', metric: '借阅', icon: FireOutlined, load: getPopularBooks },
    { id: 'collect', label: '热门收藏榜', metric: '收藏', icon: HeartOutlined, load: getCollectedBooks },
    { id: 'new', label: '新书速递', icon: ReadOutlined, load: getNewBooks },
];

function Board({ board, renderActions, revision }) {
    const [data, setBooks] = useState(null);
    const books = useBookStock(data);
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
    }, [board, attempt, revision]);

    if (failed) return <ResultState message={`暂时无法加载${board.label}`} retry={() => setAttempt(n => n + 1)} />;
    if (!books) return <ResultState ranking loading message={`正在加载${board.label}…`} />;
    if (!books.length) return <ResultState message={`暂无${board.label}数据`} />;
    if (board.metric) return <RankedBooks books={books.slice(0, 10)} metric={board.metric} renderActions={renderActions} />;
    return (
        <div className="new-arrivals">
            {books.map(book => (
                <article key={book.key} className="arrival">
                    <BookCover book={book} />
                    <div className="arrival-copy">
                        <div className="arrival-title">
                            <span>新入馆</span>
                            <h2>{book.name}</h2>
                        </div>
                        <p>{[book.author, book.publish, book.pubdate].filter(Boolean).join(' · ')}</p>
                        <p className="arrival-intro">{book.intro || '暂无内容简介'}</p>
                        <div className="detail-stock">
                            {book.type && <span className="book-tag">{book.type}</span>}
                            <Availability number={book.number} />
                        </div>
                    </div>
                    <div className="item-actions">{renderActions(book)}</div>
                </article>
            ))}
        </div>
    );
}

export default function Rankings({ renderActions, revisions }) {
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
                    <Board key={current.id} board={current} renderActions={renderActions}
                        revision={revisions?.[current.id]} />
                </section>
            </div>
        </>
    );
}

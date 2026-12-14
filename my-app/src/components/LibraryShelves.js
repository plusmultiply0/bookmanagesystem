import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Modal } from 'antd';
import { ArrowRightOutlined, BookOutlined, FireOutlined, ReadOutlined } from '@ant-design/icons';
import { baseURL, getNewBooks, getPopularBooks } from '../api/books';
import './LibraryShelves.css';

function BookCover({ book, rank }) {
    const [missing, setMissing] = useState(false);
    return (
        <span className="library-cover">
            {missing || !book.isbn ? (
                <span className="library-cover-placeholder">
                    <ReadOutlined />{book.name}
                </span>
            ) : (
                <img
                    src={`${baseURL}/images/${encodeURIComponent(book.isbn)}.jpg`}
                    alt=""
                    onError={() => setMissing(true)}
                />
            )}
            {rank && <span className="library-rank">{rank}</span>}
        </span>
    );
}

function Shelf({ title, loadBooks, ranked, onSelect }) {
    const [books, setBooks] = useState(null);
    const [failed, setFailed] = useState(false);
    const [attempt, setAttempt] = useState(0);

    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        setFailed(false);
        loadBooks(signal).then(({ data }) => {
            if (!Array.isArray(data)) throw new Error('书单格式错误');
            if (!signal.aborted) setBooks(data.slice(0, ranked ? 6 : 3));
        }).catch(() => {
            if (!signal.aborted) setFailed(true);
        });
        return () => controller.abort();
    }, [loadBooks, ranked, attempt]);

    function renderBooks() {
        if (failed) {
            return (
                <div className="library-shelf-status" role="status">
                    暂时无法加载{title}
                    <button onClick={() => setAttempt(value => value + 1)}>重新加载</button>
                </div>
            );
        }
        if (!books) return <div className="library-shelf-status" role="status">正在加载{title}…</div>;
        if (!books.length) return <div className="library-shelf-status" role="status">暂无{title}</div>;
        return (
            <ol className={ranked ? 'library-popular' : 'library-new'}>
                {books.map((book, index) => (
                    <li key={book.key}>
                        <button
                            type="button"
                            className="library-book"
                            onClick={() => onSelect(book)}
                            aria-haspopup="dialog"
                            aria-label={`查看《${book.name}》详情`}
                        >
                            <BookCover book={book} rank={ranked && index + 1} />
                            <span className="library-book-info">
                                <strong>{book.name}</strong>
                                <span>{book.author}</span>
                                {!ranked && <span className="library-summary">{book.intro}</span>}
                            </span>
                        </button>
                    </li>
                ))}
            </ol>
        );
    }

    return (
        <section className="library-shelf" aria-label={title}>
            <div className="library-shelf-heading">
                <h2>{ranked ? <FireOutlined /> : <BookOutlined />}{title}</h2>
                <Link to={ranked ? '/preview/hotRanking' : '/preview/books'}>
                    {ranked ? '查看排行' : '全部馆藏'} <ArrowRightOutlined />
                </Link>
            </div>
            {renderBooks()}
        </section>
    );
}

export default function LibraryShelves() {
    const [selected, setSelected] = useState(null);
    return (
        <div className="library-width library-shelves">
            <Shelf ranked title="热门借阅" loadBooks={getPopularBooks} onSelect={setSelected} />
            <Shelf title="新书速递" loadBooks={getNewBooks} onSelect={setSelected} />
            <Modal
                open={Boolean(selected)}
                className="library-detail"
                title={selected?.name}
                onCancel={() => setSelected(null)}
                width={560}
                footer={null}
                centered
            >
                {selected && <>
                    <div className="library-detail-meta">
                        <BookCover book={selected} />
                        <div>
                            <strong>{selected.author}</strong>
                            <p>{selected.publish} · {selected.pubdate}</p>
                            <p>ISBN {selected.isbn}</p>
                            <strong>{selected.number > 0 ? `可借 ${selected.number} 本` : '已借完'}</strong>
                        </div>
                    </div>
                    <p className="library-detail-intro">{selected.intro || '暂无内容简介'}</p>
                    <Link to={`/preview/books?q=${encodeURIComponent(selected.name)}`}>
                        在馆藏中查看 <ArrowRightOutlined />
                    </Link>
                </>}
            </Modal>
        </div>
    );
}

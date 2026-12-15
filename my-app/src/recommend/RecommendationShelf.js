import { useEffect, useState } from 'react';
import { LoadingOutlined, ReadOutlined, SwapOutlined } from '@ant-design/icons';
import { useOutletContext } from 'react-router-dom';
import { getRecommendations } from '../api/profile';
import useBookStock from '../hooks/useBookStock';
import BookItem from '../preview/BookItem';
import SectionState from '../profile/SectionState';
import { ReadingActivity, useReadingActivity } from './ReadingActivity';
import './RecommendationShelf.css';

function useRecommendations(tags) {
    const [batch, setBatch] = useState(0);
    const [result, setResult] = useState({ items: null, loading: true });

    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        getRecommendations(tags, signal).then(({ data }) => {
            if (signal.aborted) return;
            if (!Array.isArray(data) || data.some(book => book?.key == null)) throw new Error();
            setResult(({ items }) => ({
                items: data,
                same: data.length > 0 && items?.length === data.length &&
                    data.every((book, index) => book.key === items[index].key),
            }));
        }).catch(() => {
            if (!signal.aborted) setResult(({ items }) => ({ items, failed: true }));
        });
        return () => controller.abort();
    }, [tags, batch]);

    function refresh() {
        setResult({ items: result.items, loading: true });
        setBatch(n => n + 1);
    }

    return { ...result, refresh };
}

export default function RecommendationShelf({ tags, categories }) {
    const { renderActions, username } = useOutletContext();
    const { items, loading, failed, same, refresh } = useRecommendations(tags);
    const books = useBookStock(items);
    const trackView = useReadingActivity(username, items, 'recommend', books);

    return (
        <section className="taste-shelf" aria-labelledby="shelf-title">
            <header className="taste-heading">
                <h2 id="shelf-title"><ReadOutlined aria-hidden="true" />为你推荐</h2>
                {items && <button className="preview-action" disabled={loading} onClick={refresh}>
                    {loading ? <><LoadingOutlined aria-hidden="true" />加载中</>
                        : <><SwapOutlined aria-hidden="true" />换一批</>}
                </button>}
            </header>
            {!items && <SectionState title="推荐图书" failed={failed} retry={refresh} />}
            {items && failed && <p role="alert">换一批失败，已保留上次结果，请稍后重试。</p>}
            {same && <p role="status">这次推荐与上一批相同，可以再换一批。</p>}
            {items?.length === 0 && <p>暂无匹配的图书，请稍后再试。</p>}
            <div className="taste-books" aria-busy={Boolean(loading)}>
                <ReadingActivity.Provider value={trackView}>
                {books?.map(book => {
                    const match = categories.find(item => item.type === book.type);
                    return (
                        <BookItem key={book.key} book={book} actions={renderActions(book)}>
                            {match && <p className="taste-reason">
                                你在「{match.type}」有 {match.value} 条记录
                            </p>}
                        </BookItem>
                    );
                })}
                </ReadingActivity.Provider>
            </div>
        </section>
    );
}

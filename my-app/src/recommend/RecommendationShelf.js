import { useEffect, useState } from 'react';
import { LoadingOutlined, ReadOutlined, SwapOutlined } from '@ant-design/icons';
import { useOutletContext } from 'react-router-dom';
import { getRecommendations } from '../api/profile';
import useBookStock from '../hooks/useBookStock';
import BookItem from '../preview/BookItem';
import SectionState from '../profile/SectionState';
import { ReadingActivity, useReadingActivity } from './ReadingActivity';
import './RecommendationShelf.css';

function useRecommendations() {
    const [request, setRequest] = useState({ batch: 0 });
    const [result, setResult] = useState({ loading: true });

    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        getRecommendations(request.batch, signal).then(({ data }) => {
            if (signal.aborted) return;
            if (!Array.isArray(data?.items) || !Number.isInteger(data.next_batch) ||
                data.items.some(book => book?.key == null || typeof book.reason !== 'string')) throw new Error();
            setResult(({ shelf }) => ({
                shelf: data,
                same: data.items.length > 0 && shelf?.items.length === data.items.length &&
                    data.items.every((book, index) => book.key === shelf.items[index].key),
            }));
        }).catch(() => {
            if (!signal.aborted) setResult(({ shelf }) => ({ shelf, failed: true }));
        });
        return () => controller.abort();
    }, [request]);

    function load(batch) {
        setResult({ shelf: result.shelf, loading: true });
        setRequest({ batch });
    }

    return { ...result, load };
}

export default function RecommendationShelf() {
    const { renderActions, username } = useOutletContext();
    const { shelf, loading, failed, same, load } = useRecommendations();
    const books = useBookStock(shelf?.items);
    const trackView = useReadingActivity(username, shelf, 'recommend', books);

    return (
        <section className="taste-shelf" aria-labelledby="shelf-title">
            <header className="taste-heading">
                <h2 id="shelf-title"><ReadOutlined aria-hidden="true" />为你推荐</h2>
                {shelf?.batches > 1 && <div className="shelf-controls">
                    <span className="shelf-page">第 {shelf.batch + 1} / {shelf.batches} 批</span>
                    <button className="preview-action" disabled={loading} onClick={() => load(shelf.next_batch)}>
                        {loading ? <><LoadingOutlined aria-hidden="true" />加载中</>
                            : <><SwapOutlined aria-hidden="true" />换一批</>}
                    </button>
                </div>}
            </header>
            {!shelf && <SectionState title="推荐图书" failed={failed} retry={() => load(0)} />}
            {shelf && failed && <p role="alert">换一批失败，已保留上次结果，请稍后重试。</p>}
            {same && <p role="status">这次推荐与上一批相同，可以再换一批。</p>}
            {shelf?.cold_start && books.length > 0 && (
                <p className="shelf-intro">先看看馆里有哪些可借好书。浏览、收藏或借阅后，书单会逐渐贴近你的兴趣。</p>
            )}
            {books?.length === 0 && <p role="status">暂时没有新的可借图书，请稍后再来看看。</p>}
            <div className="taste-books" aria-busy={Boolean(loading)}>
                <ReadingActivity.Provider value={trackView}>
                    {books?.map(book => (
                        <BookItem key={book.key} book={book} actions={renderActions(book)}>
                            <p className="taste-reason">{book.reason}</p>
                        </BookItem>
                    ))}
                </ReadingActivity.Provider>
            </div>
        </section>
    );
}

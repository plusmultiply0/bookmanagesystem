import { useEffect, useState } from 'react';
import { BulbOutlined, LoadingOutlined, ReadOutlined, SwapOutlined } from '@ant-design/icons';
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
        getRecommendations(request.batch, signal, request.ai).then(({ data }) => {
            if (signal.aborted) return;
            if (!Array.isArray(data?.items) || !Number.isInteger(data.next_batch) ||
                data.items.some(book => book?.key == null || typeof book.reason !== 'string')) throw new Error();
            setResult(({ shelf }) => ({
                shelf: data,
                same: !request.ai && shelf?.batch !== request.batch && data.items.length > 0 && shelf?.items.length === data.items.length &&
                    data.items.every((book, index) => book.key === shelf.items[index].key),
            }));
        }).catch(error => {
            if (signal.aborted) return;
            const busy = error?.response?.status === 429;
            setResult(({ shelf }) => ({ shelf, failed: true, busy }));
        });
        return () => controller.abort();
    }, [request]);

    function load(batch, ai = false) {
        setResult({ shelf: result.shelf, loading: true });
        setRequest({ batch, ai });
    }

    return { ...result, load, ai: request.ai };
}

export default function RecommendationShelf() {
    const { renderActions, username } = useOutletContext();
    const { shelf, loading, failed, same, load, ai, busy } = useRecommendations();
    const [confirm, setConfirm] = useState(false);
    const selected = ['reranked', 'partial'].includes(shelf?.rerank_status);
    const change = (batch, rerank = false) => {
        setConfirm(false);
        load(batch, rerank);
    };
    const books = useBookStock(shelf?.items);
    const trackView = useReadingActivity(username, shelf, 'recommend', books);

    return (
        <section className="taste-shelf" aria-labelledby="shelf-title">
            <header className="taste-heading">
                <h2 id="shelf-title"><ReadOutlined aria-hidden="true" />为你推荐</h2>
                {shelf && <div className="shelf-controls">
                    {shelf.batches > 1 && <span className="shelf-page">第 {shelf.batch + 1} / {shelf.batches} 批</span>}
                    {selected ? (
                        <button className="preview-action" disabled={loading}
                            onClick={() => change(shelf.batch)}>返回常规推荐</button>
                    ) : shelf.ai_available && (
                        <button className="preview-action shelf-ai" disabled={loading}
                            aria-expanded={confirm} onClick={() => setConfirm(!confirm)}>
                            {loading && ai ? <><LoadingOutlined aria-hidden="true" />精选中</>
                                : <><BulbOutlined aria-hidden="true" />AI 精选</>}
                        </button>
                    )}
                    {shelf.batches > 1 && (
                        <button className="preview-action" disabled={loading} onClick={() => change(shelf.next_batch)}>
                            {loading && !ai ? <><LoadingOutlined aria-hidden="true" />加载中</>
                                : <><SwapOutlined aria-hidden="true" />换一批</>}
                        </button>
                    )}
                </div>}
            </header>
            {!shelf && <SectionState title="推荐图书" failed={failed} retry={() => load(0)} />}
            {confirm && <div className="shelf-consent" role="group" aria-label="AI 精选说明">
                <div>
                    <strong>让 AI 为这批书重新排序</strong>
                    <p>将候选书名、作者、分类、推荐排名和兴趣匹配标记发送给模型服务。
                        不发送账号、借阅明细或搜索词。本次选择只对这一批生效。</p>
                </div>
                <div className="shelf-controls">
                    <button className="preview-action" onClick={() => setConfirm(false)}>取消</button>
                    <button className="preview-action primary" onClick={() => change(shelf.batch, true)}>开始精选</button>
                </div>
            </div>}
            {shelf && failed && <p role="alert">
                {busy ? 'AI 精选请求较多' : ai ? 'AI 精选失败' : '换一批失败'}，已保留上次结果，请稍后重试。
            </p>}
            {shelf && ai && !loading && !failed && <p role="status" className="shelf-intro">
                {selected ? (shelf.rerank_status === 'partial'
                    ? '已按 AI 建议调整书单，部分图书由常规推荐补齐。' : '已按 AI 建议调整书单。')
                    : shelf.rerank_status === 'changed' ? '馆藏或阅读记录有更新，已为你刷新常规推荐。'
                        : '本次未能完成 AI 精选，已显示常规推荐。'}
            </p>}
            {same && <p role="status">这次推荐与上一批相同，可以再换一批。</p>}
            {shelf?.cold_start && books.length > 0 && (
                <p className="shelf-intro">先看看馆里有哪些可借好书。浏览、收藏或借阅后，书单会逐渐贴近你的兴趣。</p>
            )}
            {books?.length === 0 && <p role="status">暂时没有新的可借图书，请稍后再来看看。</p>}
            <div className="taste-books" aria-busy={Boolean(loading)}>
                <ReadingActivity.Provider value={trackView}>
                    {books?.map(book => (
                        <BookItem key={book.key} book={book} actions={renderActions(book)}>
                            <p className="taste-reason">
                                {book.reason_source === 'llm' && <span className="shelf-seal">AI 精选</span>}
                                {book.reason}
                            </p>
                        </BookItem>
                    ))}
                </ReadingActivity.Provider>
            </div>
        </section>
    );
}

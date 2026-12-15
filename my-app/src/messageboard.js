import { useState, useEffect, useRef } from 'react';
import { ArrowUpOutlined, DownOutlined } from '@ant-design/icons';
import { message } from 'antd';
import CollectionFrame from './components/CollectionFrame';
import ReaderHeader from './member/ReaderHeader';
import { memberApi } from './api/session';
import useBoardActions from './board/useBoardActions';
import Composer from './board/Composer';
import MessageCard from './board/MessageCard';
import BoardAside from './board/BoardAside';
import FeedToolbar from './board/FeedToolbar';
import FeedState from './board/FeedState';
import './preview/Preview.css';
import './board/Board.css';
import './board/Responsive.css';

const pageSize = 10;

function MessageBoard({ username, admin }) {
    const [visible, setVisible] = useState(pageSize);
    const [sort, setSort] = useState('latest');
    const [mine, setMine] = useState(false);
    const [comments, setComments] = useState(null);
    const [failed, setFailed] = useState(false);
    const [revision, setRevision] = useState(0);
    const [notice, holder] = message.useMessage();
    const loading = useRef(false);
    const actions = useBoardActions(setComments, notice, () => {
        // 如果发布后的列表请求与点赞等操作重叠，再取一次最新状态。
        if (loading.current) setRevision(n => n + 1);
    });

    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        loading.current = true;
        setFailed(false);
        memberApi.get('/mbcommentdata', { signal }).then(({ data }) => {
            if (!Array.isArray(data)) throw new Error('留言格式异常');
            if (!signal.aborted) setComments(data);
        }).catch(() => {
            if (!signal.aborted) setFailed(true);
        }).finally(() => {
            if (!signal.aborted) loading.current = false;
        });
        return () => controller.abort();
    }, [revision]);

    function published() {
        notice.success('发布成功');
        setRevision(n => n + 1);
    }

    const own = comments?.filter(post => post.fromId === username);
    const filtered = mine ? own : comments;
    const ordered = (filtered || []).slice().sort((a, b) =>
        b.settop - a.settop || (sort === 'likes' ? b.likeNum - a.likeNum : 0)
        || b.createTime - a.createTime || b.id - a.id);

    const remaining = ordered.length - visible;

    return (
        <>
            {holder}
            <header className="preview-hero board-hero">
                <div className="library-width library-copy">
                    <h1>读者留言<span aria-hidden="true">書簡</span></h1>
                    <p>推荐一本好书，或说说你对图书馆的建议。</p>
                </div>
            </header>
            <div className="library-width board-layout">
                <div className="board-main">
                    <Composer username={username} onPublished={() => {
                        setSort('latest');
                        setVisible(pageSize);
                        published();
                    }} />
                    <section aria-label="读者留言列表" className="board-feed">
                        <FeedToolbar mine={mine} onScope={value => {
                            if (mine !== value) setVisible(pageSize);
                            setMine(value);
                        }} sort={sort} onSort={value => { setVisible(pageSize); setSort(value); }}
                            total={comments?.length} own={own?.length} />
                        {(failed || !ordered.length) && <FeedState failed={failed} mine={mine} empty={filtered?.length === 0}
                            onRetry={() => setRevision(n => n + 1)} />}
                        {ordered.slice(0, visible).map(post => <MessageCard key={post.id} post={post} username={username}
                            admin={admin} actions={actions} onPublished={published} />)}
                        {ordered.length > 4 && (
                            <div className="board-paging">
                                {remaining > 0 ? (
                                    <button className="preview-action" onClick={() => setVisible(n => n + pageSize)}>
                                        <DownOutlined aria-hidden="true" />加载更多（剩余 {remaining} 条）
                                    </button>
                                ) : <span role="status">已显示全部 {ordered.length} 条留言</span>}
                                <button className="board-tool" onClick={() => window.scrollTo({ top: 0 })}>
                                    <ArrowUpOutlined aria-hidden="true" />返回顶部
                                </button>
                            </div>
                        )}
                    </section>
                </div>
                <BoardAside comments={comments} username={username} />
            </div>
        </>
    );
}

export default function BoardPage() {
    const username = localStorage.getItem('loggedUser');
    return (
        <CollectionFrame header={<ReaderHeader />}>
            <MessageBoard key={username} username={username} admin={localStorage.getItem('admin') === 'true'} />
        </CollectionFrame>
    );
}

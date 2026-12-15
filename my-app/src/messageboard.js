import { useState, useEffect } from 'react';
import { message } from 'antd';
import CollectionFrame from './components/CollectionFrame';
import ReaderHeader from './member/ReaderHeader';
import { memberApi } from './api/session';
import Composer from './board/Composer';
import MessageCard from './board/MessageCard';
import BoardAside from './board/BoardAside';
import FeedState from './board/FeedState';
import './preview/Preview.css';
import './board/Board.css';
import './board/Responsive.css';

function MessageBoard({ username, admin }) {
    const [comments, setComments] = useState(null);
    const [failed, setFailed] = useState(false);
    const [revision, setRevision] = useState(0);
    const [notice, holder] = message.useMessage();

    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        setFailed(false);
        memberApi.get('/mbcommentdata', { signal }).then(({ data }) => {
            if (!Array.isArray(data)) throw new Error('留言格式异常');
            if (!signal.aborted) setComments(data);
        }).catch(() => {
            if (!signal.aborted) setFailed(true);
        });
        return () => controller.abort();
    }, [revision]);

    function published() {
        notice.success('发布成功');
        setRevision(n => n + 1);
    }

    function change(post, updated) {
        setComments(list => updated ? list.map(item => item.id === post.id ? updated : item)
            : list.filter(item => item.id !== post.id));
    }

    const ordered = (comments || []).slice().sort((a, b) => b.settop - a.settop || b.createTime - a.createTime);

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
                    <Composer username={username} onPublished={published} />
                    <section aria-labelledby="board-title" className="board-feed">
                        <h2 id="board-title">全部留言 {comments && <small>{comments.length}</small>}</h2>
                        {(failed || !ordered.length) && <FeedState failed={failed} empty={comments?.length === 0}
                            onRetry={() => setRevision(n => n + 1)} />}
                        {ordered.map(post => <MessageCard key={post.id} post={post} username={username}
                            admin={admin} onChange={updated => change(post, updated)}
                            notice={notice} onPublished={published} />)}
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

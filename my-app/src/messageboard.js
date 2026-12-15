import { useState, useEffect } from 'react';
import { message } from 'antd';
import CollectionFrame from './components/CollectionFrame';
import ReaderHeader from './member/ReaderHeader';
import { memberApi } from './api/session';
import Composer from './board/Composer';
import MessageCard from './board/MessageCard';
import './preview/Preview.css';
import './board/Board.css';

function MessageBoard({ username, admin }) {
    const [comments, setComments] = useState([]);
    const [revision, setRevision] = useState(0);
    const [notice, holder] = message.useMessage();

    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        memberApi.get('/mbcommentdata', { signal }).then(({ data }) => {
            if (!signal.aborted) setComments(data);
        }).catch(() => {
            if (!signal.aborted) notice.error('留言加载失败，请稍后重试');
        });
        return () => controller.abort();
    }, [revision, notice]);

    function published() {
        notice.success('发布成功');
        setRevision(n => n + 1);
    }

    function change(post, updated) {
        setComments(list => updated ? list.map(item => item.id === post.id ? updated : item)
            : list.filter(item => item.id !== post.id));
    }

    const ordered = [...comments].sort((a, b) => b.settop - a.settop || b.createTime - a.createTime);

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
                        <h2 id="board-title">全部留言 <small>{comments.length}</small></h2>
                        {ordered.map(post => <MessageCard key={post.id} post={post} username={username}
                            admin={admin} onChange={updated => change(post, updated)}
                            notice={notice} onPublished={published} />)}
                    </section>
                </div>
                <aside className="board-side" aria-label="留言板信息">
                    <section className="board-panel">
                        <h2>留言须知</h2>
                        <p>欢迎分享阅读感受。推荐新书时，请写明书名和作者。</p>
                    </section>
                </aside>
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

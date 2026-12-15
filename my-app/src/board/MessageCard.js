import { useState } from 'react';
import { CommentOutlined, DeleteOutlined, LikeFilled, LikeOutlined, PushpinOutlined } from '@ant-design/icons';
import { Image, Modal } from 'antd';
import { baseURL } from '../api/base';
import { memberApi } from '../api/session';
import Composer from './Composer';
import Monogram from './Monogram';
import './MessageCard.css';

const dateFormat = new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
});

function PostedAt({ value }) {
    const date = new Date(Number(value));
    if (!Number.isFinite(date.getTime())) return null;
    return <time dateTime={date.toISOString()}>{dateFormat.format(date)}</time>;
}

function PostBody({ content }) {
    const [failed, setFailed] = useState(false);
    const match = /\[img\]([^/\\\r\n]+?)\[\/img\]/.exec(content);
    if (!match) return <p className="board-text">{content}</p>;
    const [tag, file] = match;
    const text = content.replace(tag, '').trim();
    return <>
        {text && <p className="board-text">{text}</p>}
        {failed ? <p className="board-image-error">图片暂时无法显示</p> :
            <Image src={baseURL + '/mbimages/' + encodeURIComponent(file)} alt="留言配图"
                onError={() => setFailed(true)} />}
    </>;
}

export default function MessageCard({ post, username, admin, notice, onPublished, onChange }) {
    const [replying, setReplying] = useState(false);
    const [liked, setLiked] = useState(false);
    const [busy, setBusy] = useState(false);
    const [modal, holder] = Modal.useModal();
    const pinned = Number(post.settop) === 1;
    const replies = post.child || [];

    async function change(url, payload, apply) {
        setBusy(true);
        try {
            await memberApi.post(url, payload);
            apply();
        } catch {
            notice.error('操作失败，请稍后重试');
        } finally {
            setBusy(false);
        }
    }

    function like() {
        change('/mbcommentlike', { id: post.id, type: liked ? 'unlike' : 'like' }, () => {
            onChange({ ...post, likeNum: Math.max(0, Number(post.likeNum) + (liked ? -1 : 1)) });
            setLiked(!liked);
        });
    }

    function pin() {
        const settop = pinned ? 0 : 1;
        change('/settopmbcomment', {
            id: post.id, fromId: post.fromId, createTime: String(post.createTime), settop,
        }, () => onChange({ ...post, settop }));
    }

    function remove(reply) {
        const item = reply || post;
        modal.confirm({
            title: reply ? '删除这条回复？' : '删除这条留言及其全部回复？',
            content: '删除后无法恢复。', okText: '删除', cancelText: '取消', okButtonProps: { danger: true },
            onOk: () => change('/deletembcomment', {
                type: reply ? 'child' : 'parent', id: item.id, fromId: item.fromId, createTime: String(item.createTime),
            }, () => onChange(reply ? { ...post, child: replies.filter(r => r.id !== reply.id) } : null)),
        });
    }

    return (
        <article className={'board-post board-panel' + (pinned ? ' is-pinned' : '')}>
            {holder}
            <header>
                <Monogram name={post.fromId} />
                <div className="board-author">
                    <strong>{post.fromId}</strong>
                    {post.fromId === username && <span>我</span>}
                    {pinned && <span className="board-seal"><PushpinOutlined aria-hidden="true" />置顶</span>}
                    <PostedAt value={post.createTime} />
                </div>
            </header>
            <div className="board-body">
                <PostBody content={post.content} />
                <div className="board-actions">
                    <button aria-pressed={liked} disabled={busy} onClick={like}>
                        {liked ? <LikeFilled /> : <LikeOutlined />}
                        {liked ? '已赞' : '点赞'} {post.likeNum}
                    </button>
                    <button aria-expanded={replying} onClick={() => setReplying(!replying)}>
                        <CommentOutlined />回复 {replies.length}
                    </button>
                    {admin && <>
                        <button className="board-pin" disabled={busy} onClick={pin}>
                            <PushpinOutlined />{pinned ? '取消置顶' : '置顶'}
                        </button>
                        <button className="board-delete" disabled={busy} onClick={() => remove()}>
                            <DeleteOutlined />删除
                        </button>
                    </>}
                </div>
                {replying && <Composer username={username} parent={post} onCancel={() => setReplying(false)}
                    onPublished={() => { setReplying(false); onPublished(); }} />}
                {replies.length > 0 && (
                    <ol className="board-replies" aria-label={post.fromId + '的留言回复'}>
                        {replies.map(reply => (
                            <li key={reply.id}>
                                <Monogram name={reply.fromId} />
                                <div>
                                    <div className="board-reply-meta">
                                        <strong>{reply.fromId}</strong>
                                        <PostedAt value={reply.createTime} />
                                        {admin && <button className="board-delete" disabled={busy}
                                            aria-label={'删除' + reply.fromId + '的回复'} onClick={() => remove(reply)}>
                                            <DeleteOutlined />删除
                                        </button>}
                                    </div>
                                    <p className="board-text">{reply.content}</p>
                                </div>
                            </li>
                        ))}
                    </ol>
                )}
            </div>
        </article>
    );
}

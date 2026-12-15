import { useRef, useState } from 'react';
import { DownOutlined, CommentOutlined, DeleteOutlined, MoreOutlined, LikeFilled, LikeOutlined, PushpinOutlined } from '@ant-design/icons';
import { Dropdown, Modal } from 'antd';
import Picture from './Picture';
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
    const match = /\[img\]([^/\\\r\n]+?)\[\/img\]/.exec(content);
    if (!match) return <p className="board-text">{content}</p>;
    const [tag, file] = match;
    const text = content.replace(tag, '').trim();
    return <>
        {text && <p className="board-text">{text}</p>}
        <Picture key={file} filename={file} />
    </>;
}

export default function MessageCard({ post, username, admin, actions, onPublished }) {
    const [replying, setReplying] = useState(false);
    const [expanded, setExpanded] = useState(false);
    const replyButton = useRef(null);
    const liked = actions.likes.has(post.id);
    const busy = actions.busy.has(post.id);
    const [modal, holder] = Modal.useModal();
    const pinned = Number(post.settop) === 1;
    const replies = (post.child || []).slice().sort((a, b) => a.createTime - b.createTime || a.id - b.id);
    const recent = expanded ? replies : replies.slice(-2);

    function closeReply() {
        setReplying(false);
        replyButton.current?.focus({ preventScroll: true });
    }

    function remove(reply) {
        modal.confirm({
            title: reply ? '删除这条回复？' : '删除这条留言及其全部回复？',
            content: reply ? '将删除 ' + reply.fromId + ' 的回复，删除后无法恢复。'
                : '将删除 ' + post.fromId + ' 的留言及 ' + replies.length + ' 条回复，删除后无法恢复。',
            okText: '删除', cancelText: '取消', okButtonProps: { danger: true },
            onOk: () => actions.remove(post, reply),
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
                {admin && <Dropdown placement="bottomRight" trigger={['click']} disabled={busy}
                    menu={{ items: [
                        { key: 'pin', label: pinned ? '取消置顶' : '置顶', icon: <PushpinOutlined />,
                            onClick: () => actions.pin(post) },
                        { key: 'delete', label: '删除留言', icon: <DeleteOutlined />, danger: true,
                            onClick: () => remove() },
                    ] }}>
                    <button className="board-more" aria-label={'管理' + post.fromId + '的留言'} aria-haspopup="menu"
                        disabled={busy}><MoreOutlined /></button>
                </Dropdown>}
            </header>
            <div className="board-body">
                <PostBody content={post.content} />
                <div className="board-actions">
                    <button aria-pressed={liked} disabled={busy} onClick={() => actions.like(post.id)}>
                        {liked ? <LikeFilled /> : <LikeOutlined />}
                        <span key={post.likeNum} className="board-like-count">{liked ? '已赞' : '点赞'} {post.likeNum}</span>
                    </button>
                    <button ref={replyButton} aria-expanded={replying} onClick={() => setReplying(!replying)}>
                        <CommentOutlined />回复 {replies.length}
                    </button>
                </div>
                {replying && <Composer username={username} parent={post} onCancel={closeReply}
                    onPublished={() => { closeReply(); onPublished(); }} />}
                {replies.length > 2 && (
                    <button className="board-thread-toggle" aria-expanded={expanded}
                        aria-controls={'thread-' + post.id} onClick={() => setExpanded(!expanded)}>
                        {expanded ? '收起回复' : '展开全部 ' + replies.length + ' 条回复'}<DownOutlined aria-hidden="true" />
                    </button>
                )}
                {replies.length > 0 && (
                    <ol id={'thread-' + post.id} className="board-replies" aria-label={post.fromId + '的留言回复'}>
                        {recent.map(reply => (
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

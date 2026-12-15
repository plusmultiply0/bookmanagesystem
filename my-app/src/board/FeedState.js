import { CommentOutlined, ReloadOutlined } from '@ant-design/icons';
import { Skeleton } from 'antd';

export default function FeedState({ failed, onRetry, empty, mine }) {
    if (failed) return (
        <div role="alert" className="board-panel board-state">
            <p>暂时无法加载留言，请检查网络后重试。</p>
            <button className="preview-action" onClick={onRetry}><ReloadOutlined />重新加载</button>
        </div>
    );
    if (empty) return (
        <div role="status" className="board-panel board-state">
            <CommentOutlined aria-hidden="true" />
            <strong>{mine ? '你还没有发布过留言' : '还没有留言'}</strong>
            <p>从一本想读的书开始，写下第一条留言吧。</p>
            <button className="preview-action" onClick={() => document.getElementById('board-draft').focus()}>
                写第一条留言
            </button>
        </div>
    );
    return (
        <div className="board-panel" role="status" aria-label="正在加载留言">
            <Skeleton active avatar paragraph={{ rows: 2 }} />
        </div>
    );
}

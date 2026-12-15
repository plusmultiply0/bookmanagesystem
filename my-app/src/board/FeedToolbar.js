import './FeedToolbar.css';

export default function FeedToolbar({ mine, onScope, total, own }) {
    return (
        <div className="board-toolbar">
            <div role="group" aria-label="留言范围" className="board-scopes">
                <button aria-pressed={!mine} onClick={() => onScope(false)}>
                    全部留言<small>{total}</small>
                </button>
                <button aria-pressed={mine} onClick={() => onScope(true)}>
                    我的留言<small>{own}</small>
                </button>
            </div>
        </div>
    );
}

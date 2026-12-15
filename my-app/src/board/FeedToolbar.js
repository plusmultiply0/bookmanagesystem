import './FeedToolbar.css';

export default function FeedToolbar({ mine, onScope, sort, onSort, total, own }) {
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
            <select aria-label="留言排序" value={sort} onChange={event => onSort(event.target.value)}>
                <option value="latest">最新发布</option>
                <option value="likes">最多点赞</option>
            </select>
        </div>
    );
}

import { CheckSquareOutlined, SearchOutlined } from '@ant-design/icons';
import ShelfDownload from './ShelfDownload';
import ShelfViews from './ShelfViews';
import { fields } from './query';
import './ShelfToolbar.css';

export default function ShelfToolbar({ field, setField, query, setQuery, books, grid, setGrid, filtered, clear, managing, setManaging }) {
    return (
        <div className="shelf-toolbar">
            <div className="shelf-search" role="search" aria-label="搜索收藏">
                <select aria-label="搜索字段" value={field} onChange={event => setField(event.target.value)}>
                    {Object.entries(fields).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                </select>
                <SearchOutlined aria-hidden="true" />
                <input type="search" aria-label="搜索我的收藏" placeholder={field === 'all' ? '书名、作者、ISBN 等' : '在收藏中搜索' + fields[field]}
                    value={query} onChange={event => setQuery(event.target.value)} />
            </div>
            {filtered && <div className="shelf-matches">
                <span role="status">找到 {books.length} 本</span>
                {books.length > 0 && <button type="button" onClick={clear}>清空筛选</button>}
            </div>}
            <ShelfViews grid={grid} onChange={setGrid} />
            <button type="button" className="preview-action shelf-manage" aria-pressed={managing}
                aria-label={managing ? '完成管理' : '批量管理'} disabled={!managing && !books.length}
                onClick={() => setManaging(!managing)}>
                <CheckSquareOutlined aria-hidden="true" />
                <span>{managing ? '完成' : <><span className="shelf-long">批量</span>管理</>}</span>
            </button>
            {!managing && <ShelfDownload books={books} filtered={filtered} />}
        </div>
    );
}

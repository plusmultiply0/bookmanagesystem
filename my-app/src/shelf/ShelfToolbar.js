import { useState } from 'react';
import { CheckSquareOutlined, DownloadOutlined, LoadingOutlined, SearchOutlined } from '@ant-design/icons';
import { message } from 'antd';
import ShelfViews from './ShelfViews';
import { fields } from './query';
import './ShelfToolbar.css';

export default function ShelfToolbar({ field, setField, query, setQuery, books, grid, setGrid, filtered, clear, managing, setManaging }) {
    const [exporting, setExporting] = useState(false);
    const [notice, holder] = message.useMessage();

    async function download() {
        if (exporting || !books.length) return;
        setExporting(true);
        try {
            const { exportShelf } = await import('./exportShelf');
            exportShelf(books);
            notice.success('已导出 ' + books.length + ' 本图书');
        } catch {
            notice.error('导出失败，请稍后重试');
        } finally {
            setExporting(false);
        }
    }

    return (
        <div className="shelf-toolbar">
            {holder}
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
            <button type="button" className="preview-action shelf-download"
                aria-label={filtered ? '导出结果' : '导出收藏'} onClick={download}
                disabled={exporting || !books.length} aria-busy={exporting}
                title={filtered ? '导出所有匹配的图书' : '导出全部收藏'}>
                {exporting ? <LoadingOutlined /> : <DownloadOutlined aria-hidden="true" />}
                <span>{exporting ? '正在导出' : <>导出<span className="shelf-long">{filtered ? '结果' : '收藏'}</span></>}</span>
            </button>
        </div>
    );
}

import { useState } from 'react';
import { DownloadOutlined, LoadingOutlined, SearchOutlined } from '@ant-design/icons';
import { message } from 'antd';
import ShelfViews from './ShelfViews';
import './ShelfToolbar.css';

const fields = {
    name: '书名', author: '作者', isbn: 'ISBN', type: '分类', publish: '出版社',
};

export default function ShelfToolbar({ field, setField, query, setQuery, books, grid, setGrid }) {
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
                <input type="search" aria-label="搜索我的收藏" placeholder={'在收藏中搜索' + fields[field]}
                    value={query} onChange={event => setQuery(event.target.value)} />
            </div>
            {query.trim() && <span className="shelf-matches" role="status">找到 {books.length} 本</span>}
            <ShelfViews grid={grid} onChange={setGrid} />
            <button type="button" className="preview-action shelf-download" onClick={download}
                disabled={exporting || !books.length} aria-busy={exporting}
                title={query.trim() ? '导出所有匹配的图书' : '导出全部收藏'}>
                {exporting ? <LoadingOutlined /> : <DownloadOutlined aria-hidden="true" />}
                {exporting ? '正在导出' : query.trim() ? '导出结果' : '导出收藏'}
            </button>
        </div>
    );
}

import { useState } from 'react';
import { DownloadOutlined, LoadingOutlined } from '@ant-design/icons';
import { message } from 'antd';

export default function ShelfDownload({ books, filtered, selected }) {
    const target = selected ? '所选' : filtered ? '结果' : '收藏';
    const [exporting, setExporting] = useState(false);
    const [notice, holder] = message.useMessage();

    async function download() {
        if (exporting || !books.length) return;
        setExporting(true);
        try {
            const { exportShelf } = await import('./exportShelf');
            exportShelf(books, selected ? '所选收藏.xlsx' : '我的收藏.xlsx');
            notice.success('已导出 ' + books.length + ' 本图书');
        } catch {
            notice.error('导出失败，请稍后重试');
        } finally {
            setExporting(false);
        }
    }

    return (
        <>
            {holder}
            <button type="button" className="preview-action shelf-download" onClick={download}
                aria-label={'导出' + target} disabled={exporting || !books.length} aria-busy={exporting}
                title={selected ? '仅导出勾选的图书' : filtered ? '导出所有匹配的图书' : '导出全部收藏'}>
                {exporting ? <LoadingOutlined /> : <DownloadOutlined aria-hidden="true" />}
                <span>{exporting ? '正在导出' : <>导出<span className="shelf-long">{target}</span></>}</span>
            </button>
        </>
    );
}

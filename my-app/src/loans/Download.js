import { DownloadOutlined } from '@ant-design/icons';
import { message } from 'antd';
import { localDate } from './loanDates';

function cell(value) {
    // 保留换行和引号，避免表格软件把书名等外部文本识别成公式。
    const raw = String(value ?? '');
    const text = /^[\s\u0000-\u001f]*[=+@-]/.test(raw) ? "'" + raw : raw;
    return '"' + text.replace(/"/g, '""') + '"';
}

export function csv(rows) {
    const header = ['书名', '作者', 'ISBN', '分类', '借出日期', '归还日期', '归还状态', '借阅天数'];
    const records = rows.map(row => [row.name, row.book?.author, row.book?.isbn, row.book?.type,
        row.borrowdate, row.returndate, row.returndate ? '已归还' : '未归还', row.days]);
    return '\uFEFF' + [header, ...records].map(record => record.map(cell).join(',')).join('\r\n');
}

export default function Download({ rows }) {
    function download() {
        let url;
        try {
            const file = new Blob([csv(rows)], { type: 'text/csv;charset=utf-8' });
            url = URL.createObjectURL(file);
            const link = document.createElement('a');
            link.href = url;
            link.download = '借阅历史-' + localDate(new Date()) + '.csv';
            document.body.appendChild(link);
            try { link.click(); } finally { link.remove(); }
        } catch {
            message.error('导出失败，请检查浏览器下载权限后重试');
        } finally {
            if (url) setTimeout(() => URL.revokeObjectURL(url), 1000);
        }
    }
    return <button className="preview-action" type="button" disabled={!rows.length}
        title={'导出筛选后的全部 ' + rows.length + ' 条记录'} onClick={download}>
        <DownloadOutlined aria-hidden="true" />导出 CSV
    </button>;
}

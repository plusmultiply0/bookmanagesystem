import { DownloadOutlined } from '@ant-design/icons';
import { message } from 'antd';
import { localDate } from './loanDates';

function cell(value) {
    // 保留换行和引号，避免表格软件把书名等外部文本识别成公式。
    const raw = String(value ?? '');
    let first = 0;
    while (first < raw.length && (raw.charCodeAt(first) < 32 || !raw[first].trim())) first++;
    const text = /[=+@-]/.test(raw.charAt(first)) ? "'" + raw : raw;
    return '"' + text.replace(/"/g, '""') + '"';
}

function historyRows(rows) {
    const header = ['书名', '作者', 'ISBN', '分类', '借出日期', '归还日期', '归还状态', '借阅天数'];
    const records = rows.map(row => [row.name, row.book?.author, row.book?.isbn, row.book?.type,
        row.borrowdate, row.returndate, row.returndate ? '已归还' : '未归还', row.days]);
    return [header, ...records];
}

function billRows(rows) {
    const header = ['书名', '借出日期', '应还日期', '归还状态', '超期天数', '册数', '缴费状态', '待缴金额（元）', '已缴计费参考（元）'];
    const records = rows.map(({ name, borrowdate, shouldreturndate, isreturnbook, bill }) => [
        name, borrowdate, shouldreturndate, Number(isreturnbook) === 1 ? '已归还' : '未归还',
        bill.days, bill.count, bill.paid ? '已缴纳' : '待缴纳',
        bill.paid ? '' : bill.amount.toFixed(2), bill.paid ? bill.amount.toFixed(2) : '',
    ]);
    return [header, ...records];
}

export function csv(rows, bills = false) {
    const data = bills ? billRows(rows) : historyRows(rows);
    data[0].push('借阅流水号');
    rows.forEach((row, i) => data[i + 1].push(row.loan_id || ''));
    return '\uFEFF' + data.map(record => record.map(cell).join(',')).join('\r\n');
}

export default function Download({ rows, bills }) {
    function download() {
        let url;
        try {
            const file = new Blob([csv(rows, bills)], { type: 'text/csv;charset=utf-8' });
            url = URL.createObjectURL(file);
            const link = document.createElement('a');
            link.href = url;
            link.download = (bills ? '违约账单-' : '借阅历史-') + localDate(new Date()) + '.csv';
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

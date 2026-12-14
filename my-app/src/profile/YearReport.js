import { useState } from 'react';
import { FileTextOutlined } from '@ant-design/icons';
import { Modal } from 'antd';
import './YearReport.css';

function Summary({ year, months, saved }) {
    const rows = months.flatMap((records, i) => records.map(row => ({ ...row, month: i + 1 })));
    const peak = Math.max(...months.map(records => records.length));
    const busiest = months.flatMap((records, i) => records.length === peak ? [i + 1] : []);
    const days = new Set(rows.map(row => row.month + '-' + row.day)).size;
    const first = rows[0];
    const last = rows[rows.length - 1];
    const dated = saved.filter(book => book.savedOn?.startsWith(year + '-'));
    const unknown = saved.filter(book => !book.savedOn).length;
    const bookLabel = item => `${item.month} 月 ${item.day} 日 · 《${item.name || '书名未记录'}》`;
    return (
        <>
            <div className="year-art"><strong>{year}</strong> 年</div>
            <dl className="year-numbers">
                <div><dt>借阅次数</dt><dd>{rows.length}</dd></div>
                <div><dt>借阅天数</dt><dd>{days}</dd></div>
                <div><dt>借阅月份数</dt><dd>{months.filter(month => month.length).length}</dd></div>
                <div><dt>当年收藏</dt><dd>{dated.length}</dd></div>
            </dl>
            {first ? <dl className="year-notes">
                <div><dt>首次借阅</dt><dd>{bookLabel(first)}</dd></div>
                {last !== first && <div><dt>最近借阅</dt><dd>{bookLabel(last)}</dd></div>}
                <div><dt>借阅最多</dt><dd>{busiest.join('、')} 月 · {peak} 次</dd></div>
            </dl> : <p>本年没有可统计的借阅记录。</p>}
            {dated.length > 0 && <p className="year-saved">当年收藏 · {dated.slice(0, 3).map(book =>
                '《' + book.name + '》').join('、')}{dated.length > 3 && ' 等'}</p>}
            <p className="year-note">按借阅日期统计。收藏仅统计当年加入且仍保留的图书。
                {unknown > 0 && `另有 ${unknown} 本收藏没有日期，未计入年度数据。`}</p>
        </>
    );
}

export default function YearReport({ year, months, saved }) {
    const [open, setOpen] = useState(false);
    return (
        <>
            <button className="study-link" aria-haspopup="dialog" onClick={() => setOpen(true)}>
                <FileTextOutlined aria-hidden="true" />年度阅读报告
            </button>
            <Modal open={open} centered title="年度阅读报告" width={570} footer={null} destroyOnClose
                wrapClassName="study-dialog year-report" onCancel={() => setOpen(false)}>
                <Summary year={year} months={months} saved={saved} />
            </Modal>
        </>
    );
}

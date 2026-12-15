import { useContext, useEffect, useState } from 'react';
import { ReadingActivity } from '../recommend/ReadingActivity';
import { Modal } from 'antd';
import { Availability, BookCover } from './BookItem';
import './BookDetail.css';

function BookSummary({ text }) {
    const [expanded, setExpanded] = useState(false);
    const long = text && text.length > 150;
    return (
        <section className="book-summary">
            <h3>内容简介</h3>
            <p>{long && !expanded ? text.slice(0, 150) + '…' : text || '暂无内容简介'}</p>
            {long && <button aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
                {expanded ? '收起简介' : '展开全文'}
            </button>}
        </section>
    );
}

export default function BookDetail({ book, children }) {
    const trackView = useContext(ReadingActivity);
    const [open, setOpen] = useState(null);
    useEffect(() => {
        if (!open) return;
        // 收藏按钮请求期间会被禁用，焦点可能移出弹窗。先让上层借阅确认处理 Esc。
        function closeOnEscape(event) {
            if (event.key === 'Escape' && !event.isComposing && !event.defaultPrevented) {
                setOpen(false);
            }
        }
        window.addEventListener('keydown', closeOnEscape);
        return () => window.removeEventListener('keydown', closeOnEscape);
    }, [open]);

    const metadata = [
        ...('savedOn' in book ? [['收藏日期', book.savedOn || '日期未知']] : []),
        ['出版社', book.publish], ['出版日期', book.pubdate],
        ['ISBN', book.isbn], ['定价', book.price != null ? book.price + ' 元' : null],
    ];
    return (
        <>
            <button className="preview-action detail-trigger" onClick={() => {
                setOpen(true);
                trackView?.(book.key);
            }}
                aria-label={`查看《${book.name}》详情`} aria-haspopup="dialog">详情</button>
            {open !== null && <Modal open={open} afterClose={() => setOpen(null)} onCancel={() => setOpen(false)} centered destroyOnClose
                wrapClassName="book-dialog" title="图书详情" width={650}
                footer={<div className="detail-actions">{children}</div>}>
                <div className="detail-body">
                    <div className="detail-heading">
                        <BookCover book={book} />
                        <div>
                            <h2>{book.name}</h2>
                            <p>{book.author || '作者未详'}</p>
                            <div className="detail-stock">
                                {book.type && <span className="book-tag">{book.type}</span>}
                                <Availability number={book.number} />
                            </div>
                            <dl>
                                {metadata.map(([label, value]) => <div key={label}>
                                    <dt>{label}</dt><dd>{value || '暂无'}</dd>
                                </div>)}
                            </dl>
                        </div>
                    </div>
                    <BookSummary text={book.intro} />
                </div>
            </Modal>}
        </>
    );
}

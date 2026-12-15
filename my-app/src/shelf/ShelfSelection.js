import { useEffect, useState } from 'react';
import { Modal } from 'antd';
import ShelfDownload from './ShelfDownload';
import './ShelfSelection.css';

export function useSelection(books, pageBooks, managing) {
    const [ids, setIds] = useState(new Set());
    useEffect(() => {
        if (!managing) setIds(new Set());
    }, [managing]);
    const selected = books.filter(book => ids.has(book.isbn));
    const pageIds = pageBooks.map(book => book.isbn).filter(Boolean);
    const pageCount = pageIds.filter(isbn => ids.has(isbn)).length;
    const allPage = pageIds.length > 0 && pageCount === pageIds.length;

    function change(isbns, value) {
        setIds(previous => {
            const next = new Set(previous);
            for (const isbn of isbns) {
                if (value) next.add(isbn);
                else next.delete(isbn);
            }
            return next;
        });
    }

    function checkbox(book) {
        const checked = ids.has(book.isbn);
        return (
            <label className="shelf-check">
                <input type="checkbox" aria-label={'选择《' + book.name + '》'} checked={checked}
                    disabled={!book.isbn} onChange={event => change([book.isbn], event.target.checked)} />
                {checked ? '已选择' : '选择'}
            </label>
        );
    }

    return {
        selected, checkbox, allPage, partialPage: !allPage && pageCount > 0,
        togglePage: () => change(pageIds, !allPage),
        selectAll: () => setIds(new Set(books.map(book => book.isbn).filter(Boolean))),
        clear: () => setIds(new Set()),
    };
}

export function SelectionBar({ selection, total, multiple, onRemove }) {
    const [review, setReview] = useState(null);
    const [submitting, setSubmitting] = useState(false);

    async function submit() {
        if (!review || submitting) return;
        setSubmitting(true);
        try {
            await onRemove(review.map(book => book.isbn));
        } finally {
            setSubmitting(false);
            setReview(null);
        }
    }

    const { selected, allPage, partialPage, togglePage, selectAll, clear } = selection;
    return (
        <div className="shelf-selection" role="group" aria-label="批量管理">
            <label>
                <input type="checkbox" ref={input => { if (input) input.indeterminate = partialPage; }}
                    checked={allPage} onChange={togglePage} />
                本页全选
            </label>
            {multiple && <button type="button" onClick={selectAll}>全选结果（{total}）</button>}
            <span role="status">已选 <strong>{selected.length}</strong> 本</span>
            <button type="button" onClick={clear} disabled={!selected.length}>清空选择</button>
            <ShelfDownload books={selected} selected />
            <button type="button" className="shelf-remove" disabled={!selected.length || submitting}
                onClick={() => setReview(selected)} aria-haspopup="dialog">取消所选收藏</button>
            <Modal centered open={Boolean(review)} title={'取消 ' + (review?.length ?? 0) + ' 本收藏？'}
                onCancel={() => setReview(null)} onOk={submit} confirmLoading={submitting}
                cancelButtonProps={{ disabled: submitting }} okButtonProps={{ danger: true }}
                maskClosable={!submitting} closable={!submitting} keyboard={!submitting}
                cancelText="保留收藏" okText="确认取消" width={420}>
                <ul className="shelf-review">
                    {review?.map(book => <li key={book.isbn}>《{book.name}》 · {book.author || '作者未详'}</li>)}
                </ul>
                <p>仅从我的收藏移除，已有借阅记录会保留。</p>
            </Modal>
        </div>
    );
}

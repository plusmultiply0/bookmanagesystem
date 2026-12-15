import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Modal } from 'antd';
import { CalendarOutlined, ReadOutlined } from '@ant-design/icons';
import { activeLoans, activeBook } from '../loans/active';
import { getReaderLoans, borrowBook } from '../api/books';
import { BookCover } from '../preview/BookItem';
import useReaderList from './useReaderList';
import './Loans.css';

function requestId() {
    // 只用于标识一次确认操作，账号身份由后端登录会话确定。
    return window.crypto?.randomUUID?.() || Date.now() + '-' + Math.random().toString(36).slice(2);
}

function localDate(date) {
    return [date.getFullYear(), date.getMonth() + 1, date.getDate()]
        .map(value => String(value).padStart(2, '0')).join('-');
}

export function loanDates(today) {
    const lastDay = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 30);
    return { borrowdate: localDate(today), shouldreturndate: localDate(lastDay) };
}

export function useLoans(username, message, onStock) {
    const { items, setItems, failed, retry } = useReaderList(getReaderLoans, username);
    const [request, setRequest] = useState(null);
    const [visible, setVisible] = useState(false);
    const trigger = useRef(null);
    const [uncertain, setUncertain] = useState(false);
    const [busy, setBusy] = useState(false);
    const [revision, setRevision] = useState(0);
    const submitting = useRef(false);
    const active = useMemo(() => activeLoans(items), [items]);

    useEffect(() => {
        if (!visible) return;
        // 弹窗完成入场动画前，焦点可能还在下层详情按钮上。
        function onEscape(event) {
            if (event.key !== 'Escape' || event.isComposing) return;
            event.stopPropagation();
            if (!submitting.current) setVisible(false);
        }
        document.addEventListener('keydown', onEscape, true);
        return () => document.removeEventListener('keydown', onEscape, true);
    }, [visible]);

    function open(book, button) {
        if (!items || !(book.number > 0)) return;
        const overdue = items.some(item => Number(item.isreturnbook) === 0 &&
            (item.overdue_days != null ? item.overdue_days > 0
                : Math.round((Date.now() - Number(item.borrowtimestamp)) / 86400000) > 31));
        const previous = activeBook(active, book);
        const dates = loanDates(new Date());
        // 再借是新流水，最终应还日由服务端确认。
        trigger.current = button;
        setRequest({ book, previous, overdue, dates, requestId: requestId() });
        setUncertain(false);
        setVisible(true);
    }

    async function confirm() {
        if (submitting.current || uncertain || !visible || !request || request.overdue) return;
        submitting.current = true;
        setBusy(true);
        const { book, dates } = request;
        const timestamp = Date.now();
        try {
            const { data } = await borrowBook({
                borrowusr: username, name: book.name, book_id: Number(book.key), isbn: book.isbn,
                request_id: request.requestId,
                borrownum: 1, ...dates, timestamp,
            });
            onStock(book.key, data.number ?? book.number - 1);
            if (data.replayed) retry();
            else setItems(list => [...list, { book_id: Number(book.key), name: book.name, number: 1,
                isreturnbook: 0, borrowtimestamp: timestamp, ...dates, ...data.loan }]);
            setRevision(value => value + 1);
            setVisible(false);
            message.success('借阅成功，请于 ' + (data.loan?.shouldreturndate || dates.shouldreturndate) + ' 前归还');
        } catch (error) {
            if (error.response?.status === 409 && error.response.data?.number === 0) {
                onStock(book.key, 0);
                setVisible(false);
                message.warning('本书已借完，请选择其他图书');
            } else if ([400, 403, 404, 409].includes(error.response?.status)) {
                setVisible(false);
                message.warning(error.response.data?.msg || '借阅状态有变化，请刷新核对');
                retry();
            } else {
                setUncertain(true);
            }
        } finally {
            submitting.current = false;
            setBusy(false);
        }
    }

    function afterClose() {
        trigger.current?.focus({ preventScroll: true });
        trigger.current = null;
        setRequest(null);
    }

    return { open, active, ready: items !== null, failed, retry, revision, request, visible, afterClose, uncertain,
        busy, confirm, close: () => { if (!submitting.current) setVisible(false); } };
}

export function BorrowButton({ book, loans }) {
    const available = book.number > 0;
    const borrowed = activeBook(loans.active, book);
    return (
        <button type="button" className="preview-action primary borrow" aria-haspopup="dialog"
            disabled={!available || !loans.ready || loans.busy} onClick={event => loans.open(book, event.currentTarget)}
            title={borrowed ? `已借 ${borrowed.number} 本，应还日期 ${borrowed.shouldreturndate}` : undefined}>
            {!available ? '不可借' : borrowed ? '再借' : '借阅'}
        </button>
    );
}

export function LoanDialog({ loans }) {
    const { request, busy, confirm, close, uncertain } = loans;
    if (!request) return null;
    const { book, previous, overdue, dates } = request;
    return (
        <Modal centered open={loans.visible} afterClose={loans.afterClose} focusTriggerAfterClose={false}
            width={420} wrapClassName="loan-dialog" zIndex={1050}
            title={<><ReadOutlined /> {overdue ? '暂时无法借阅' : '确认借阅'}</>}
            onCancel={close} closable={!busy} maskClosable={!busy} keyboard={false}
            confirmLoading={busy} cancelButtonProps={{ disabled: busy }}
            cancelText="取消" okText="确认借阅" onOk={confirm}
            footer={overdue ? <Link to="/home/defaultRecord">查看图书违约记录 →</Link>
                : uncertain ? <Link to="/home/borrowList">查看我的借阅 →</Link> : undefined}>
            {overdue ? <p>你有超期未归还的图书，请先还书并处理相关罚金。</p> : <>
                <div className="loan-title">
                    <BookCover book={book} />
                    <div>
                        <h2>{book.name}</h2>
                        <p>{book.author}</p>
                        <span>本次借阅 1 本{previous && ` · 已借 ${previous.number} 本`}</span>
                    </div>
                </div>
                <div className="loan-due">
                    <CalendarOutlined /> 预计应还 <strong>{dates.shouldreturndate}</strong>
                </div>
                {previous && <p>本次单独计算 30 天借期，以确认结果为准。</p>}
                {uncertain && <p role="alert">借阅结果暂时无法确认，请先核对借阅列表，避免重复借阅。</p>}
            </>}
        </Modal>
    );
}

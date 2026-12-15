import { useRef, useState } from 'react';
import { RelatedLink } from './LedgerTools';
import { Modal, message } from 'antd';
import { memberApi } from '../api/session';
import { charge } from './loanDates';
import { Cover, BookTitle } from './LoanBook';
import './ReturnAction.css';

export async function requestReturn(row, username) {
    const { count, pending } = row.state;
    const { data } = await memberApi.post('/beforetoreturn', {
        id: row.id, name: row.name, borrowusr: username, expectedCount: count, expectedPending: pending,
        ...(row.loan_id && { loan_id: row.loan_id, version: row.version }),
    });
    return { version: data.version, ischecking: 1, borrownum: data.borrownum ?? count - 1, returnnum: data.returnnum ?? pending + 1 };
}

export default function ReturnAction({ row, username, fees, source, now }) {
    const [open, setOpen] = useState(false);
    const [busy, setBusy] = useState(false);
    const lock = useRef(false);
    const { pending, count, rejected, kind } = row.state;
    if (row.issue) return <span>请联系管理员核对</span>;
    const review = count === 0;
    const label = review ? '查看申请' : rejected ? '重新申请' : pending ? '再还 1 册' : '申请归还';

    async function apply() {
        if (review || lock.current) return;
        lock.current = true;
        setBusy(true);
        try {
            const patch = await requestReturn(row, username);
            source.setItems(list => list.map(item => item.id === row.id ? { ...item, ...patch } : item));
            message.success('已提交 1 册归还申请，请等待管理员审核');
        } catch (error) {
            message.error(error.response?.data?.msg || '未确认提交结果，正在重新核对借阅状态');
            source.retry();
        } finally {
            setOpen(false);
            lock.current = false;
            setBusy(false);
        }
    }

    const unpaid = open && fees.items?.some(record => {
        if (row.loan_id ? record.loan_id !== row.loan_id
            : record.name !== row.name || record.borrowdate !== row.borrowdate) return false;
        const bill = charge(record, now);
        return bill?.days > 0 && !bill.paid;
    });
    return (
        <>
            {kind === 'late' && <RelatedLink row={row} className="loan-fees-link" to="/home/defaultRecord">查看违约</RelatedLink>}
            <button className={'preview-action' + (review ? '' : ' primary')} type="button"
                disabled={!pending && !count} aria-haspopup="dialog" onClick={() => setOpen(true)}>
                {label}
            </button>
            {open && <Modal open centered title={review ? '归还待审核' : rejected ? '重新申请归还' : '确认归还申请'} width={440}
                onCancel={() => setOpen(false)} closable={!busy} maskClosable={!busy} keyboard={!busy}
                confirmLoading={busy} cancelButtonProps={{ disabled: busy }} cancelText="取消"
                okText="确认申请" onOk={apply} footer={review ? null : undefined}>
                <div className="return-book"><Cover row={row} /><BookTitle row={row} /></div>
                <p>在借 {count} 册 · 待审核 {pending} 册 · 应还 {row.shouldreturndate || '日期未知'}</p>
                <p>{review ? '申请已提交，管理员审核通过后完成归还。' : '本次申请归还 1 册，审核通过后完成归还。'}</p>
                {rejected && <p className="return-reminder">上次申请未通过，册数已退回在借清单。请核对书目后重新申请，如有疑问请联系管理员。</p>}
                {pending > 0 && count > 0 && <p>另有 {pending} 册正在审核。本次提交后，还有 {count - 1} 册可申请。</p>}
                {unpaid && <p className="return-reminder">有待处理的超期费用。<RelatedLink row={row} to="/home/defaultRecord">查看费用明细 →</RelatedLink></p>}
                {fees.failed && <p>暂时无法核对费用，<button onClick={fees.retry}>重新查询</button></p>}
            </Modal>}
        </>
    );
}

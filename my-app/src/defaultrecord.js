import { orderBills } from './loans/loanOrder';
import LedgerTools, { useLedger, matches, Period, Choice, TargetNote } from './loans/LedgerTools';
import RecordState from './loans/RecordState';
import { useRef, useState } from 'react';
import { WalletOutlined, ClockCircleOutlined, CheckCircleOutlined, FileTextOutlined } from '@ant-design/icons';
import { Modal, message } from 'antd';
import { memberApi } from './api/session';
import { getReaderLoans } from './api/books';
import useReaderList from './member/useReaderList';
import Pages from './loans/Pages';
import Download from './loans/Download';
import FeeCard from './loans/FeeCard';
import { charge } from './loans/loanDates';
import { Summary, useClock } from './loans/Summary';
import { Cover, BookTitle } from './loans/LoanBook';

export function DefaultRecord({ username }) {
    const source = useReaderList(getReaderLoans, username);
    const now = useClock();
    const ledger = useLedger(username, 'bills');
    const [receipt, setReceipt] = useState(null);
    const filter = ledger.q.status;
    const rows = (source.items || []).map(row => ({ ...row, bill: charge(row, now) }));
    const unknown = rows.filter(row => !row.bill);
    const records = rows.filter(row => row.bill?.days > 0);
    const unpaid = records.filter(row => !row.bill.paid);
    const open = records.filter(row => Number(row.isreturnbook) === 0);
    const paid = records.filter(row => row.bill.paid);
    const sum = unpaid.reduce((total, row) => total + row.bill.amount, 0);
    const selected = matches(records, ledger.q);
    const filtered = selected.filter(row => {
        if (filter === 'paid' && !row.bill.paid) return false;
        if (filter === 'unpaid' && row.bill.paid) return false;
        if (filter === 'open' && Number(row.isreturnbook) !== 0) return false;
        return !ledger.q.returned || (ledger.q.returned === 'yes') === (Number(row.isreturnbook) === 1);
    });
    const visible = orderBills(filtered, ledger.q.order);
    return (
        <>
            <Summary label="违约概览" active={filter} onSelect={status => ledger.change({ status })} metrics={[
                ['unpaid', '待缴罚金', WalletOutlined, source.items && sum.toFixed(2), '元', 'red'],
                ['open', '逾期未还', ClockCircleOutlined, source.items && open.reduce((n, row) => n + row.bill.count, 0), '册', 'amber'],
                ['paid', '已缴记录', CheckCircleOutlined, source.items && paid.length, '笔', 'green'],
                ['all', '违约记录', FileTextOutlined, source.items && records.length, '条', 'blue'],
            ]} />
            {source.items && <TargetNote ledger={ledger} rows={records} />}
            {records.length > 0 && <LedgerTools ledger={ledger}>
                <Period ledger={ledger} rows={records} />
                <Choice ledger={ledger} field="status" label="违约状态" options={{
                    all: '全部账单', unpaid: '待缴纳', paid: '已缴记录', open: '逾期未还',
                }} />
                <Choice ledger={ledger} field="returned" label="归还状态"
                    options={{ '': '全部归还状态', no: '未归还', yes: '已归还' }} />
                <Choice ledger={ledger} field="order" label="账单排序" options={{
                    '': '待处理优先', amount: '金额从高到低', low: '金额从低到高', days: '超期最长', shortest: '超期最短',
                }} />
            </LedgerTools>}
            {receipt && <div role="status" className="fee-receipt">
                <CheckCircleOutlined aria-hidden="true" />
                <span>《{receipt.name}》已模拟缴费 ¥{receipt.amount.toFixed(2)}，未发生实际扣款。</span>
                <button type="button" onClick={() => { ledger.show({ status: 'paid' }); setReceipt(null); }}>查看已缴</button>
                <button type="button" aria-label="关闭缴费提示" onClick={() => setReceipt(null)}>×</button>
            </div>}
            {unknown.length > 0 && <p role="alert">有 {unknown.length} 条记录缺少有效时间或数量，未计入费用，请联系管理员核对。</p>}
            <RecordState source={source} page="fees" size={visible.length}
                incomplete={unknown.length > 0} clear={ledger.filtered ? ledger.clear : null}>
                <div className="ledger-heading">
                    <h2>违约账单<small>{visible.length} 笔</small></h2>
                    <Download rows={visible} bills />
                </div>
                <p className="fee-rule">新借阅从应还日次日起每册每天 1 元，归还待审核期间暂停计费。历史借阅沿用原 31 天取整规则，已缴金额仅供参考。</p>
                <Pages rows={visible} ledger={ledger}>
                    {page => page.map(row => (
                        <FeeCard key={row.id} row={row}>
                            {!row.issue && !row.bill.paid && <PayFine username={username} row={row} source={source} onPaid={setReceipt} />}
                        </FeeCard>
                    ))}
                </Pages>
            </RecordState>
        </>
    );
}

function PayFine({ row, username, source, onPaid }) {
    const [open, setOpen] = useState(false);
    const [busy, setBusy] = useState(false);
    const lock = useRef(false);

    async function confirm() {
        if (lock.current || row.bill.paid) return;
        lock.current = true;
        setBusy(true);
        try {
            await memberApi.post('/defaultpay', {
                username, id: row.id, name: row.name, ...(row.loan_id && { loan_id: row.loan_id }),
            });
            source.setItems(items => items.map(item => item.id === row.id ? { ...item, ispayfine: 1 } : item));
            onPaid({ name: row.name, amount: row.bill.amount });
        } catch (error) {
            message.error(error.response?.data?.msg || '未确认处理结果，正在重新核对记录');
            source.retry();
        } finally {
            setOpen(false);
            lock.current = false;
            setBusy(false);
        }
    }

    return (
        <>
            <button type="button" className="preview-action primary" aria-haspopup="dialog"
                onClick={() => setOpen(true)}>模拟缴费</button>
            {open && <Modal title="确认模拟缴费" open centered width={440}
                okText="确认模拟缴费" cancelText="取消" onOk={confirm} onCancel={() => setOpen(false)}
                confirmLoading={busy} cancelButtonProps={{ disabled: busy }}
                keyboard={!busy} maskClosable={!busy} closable={!busy}>
                <div className="return-book"><Cover row={row} /><BookTitle row={row} /></div>
                <p>每册每天 1 元 × {row.bill.days} 天 × {row.bill.count} 册</p>
                <p>本次模拟金额 <strong>¥{row.bill.amount.toFixed(2)}</strong></p>
                <p className="return-reminder">仅将这笔记录标记为已缴纳，未接入支付渠道，不会实际扣款。</p>
            </Modal>}
        </>
    );
}

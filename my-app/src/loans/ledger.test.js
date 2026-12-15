import { activeBook, activeLoans } from './active';
import { charge } from './loanDates';
import { matches } from './LedgerTools';
import { orderLoans, orderBills } from './loanOrder';
import { monthlyCounts, distribution } from './HistoryCharts';
import { csv } from './Download';

const book = { name: '春山', author: '林秋', isbn: '978-9', type: '文学' };
const row = { name: book.name, book, borrowdate: '2024-2-29', shouldreturndate: '2024-03-29', state: { count: 1 } };
const other = { ...row, book: null, borrowdate: '2025-02-29', shouldreturndate: '', state: { count: 0 } };

test('全角 ISBN、分类、月份、作者可组合且忽略缺失书目和无效日期', () => {
    expect(matches([row, other], { keyword: '９７８９', field: 'isbn', category: '文学', month: '2' })).toEqual([row]);
    expect(matches([row], { field: 'name', keyword: '林秋' })).toHaveLength(0);
    expect(matches([row, other], { keyword: ' 林秋 ' })).toEqual([row]);
    expect(matches([row, other], { month: '2' })).toEqual([row]);
    expect(matches([row, other], { target: { name: '春山', borrowdate: '2024-02-29' } })).toEqual([row]);
    expect(matches([row, other], { target: { name: '春山', borrowdate: '2023-01-01' } })).toHaveLength(2);
});

test('应还日期缺失排末位，借阅图表按有效日期统计并单列未知分类', () => {
    expect(orderLoans([other, row], 'remaining')).toEqual([row, other]);
    expect(orderLoans([other, row], 'due')).toEqual([row, other]);
    expect(monthlyCounts([row, other], '2024')[1]).toBe(1);
    expect(monthlyCounts([row, other], '2025')[1]).toBe(0);
    expect(distribution([row, other, row])).toEqual([['文学', 2], ['', 1]]);
    const types = Array.from({ length: 8 }, (_, i) => ({ book: { type: '分类' + i } }));
    expect(distribution(types).slice(-1)).toEqual([[null, 4]]);
});

test('优先待处理，金额和天数独立排序，账单分列参考和待缴金额', () => {
    const paid = { ...row, bill: { paid: true, amount: 12, days: 3, count: 4 }, isreturnbook: 0 };
    const due = { ...row, bill: { paid: false, amount: 6, days: 6, count: 1 }, isreturnbook: 1 };
    expect(orderBills([paid, due])).toEqual([due, paid]);
    expect(orderBills([paid, due], 'days')).toEqual([due, paid]);
    expect(orderBills([due, paid], 'amount')).toEqual([paid, due]);
    const lines = csv([due, paid], true).split('\r\n');
    expect(lines[1]).toContain('"待缴纳","6.00",""');
    expect(lines[2]).toContain('"已缴纳","","12.00"');
});

test('CSV 保留中文、换行与双引号并转义公式', () => {
    const result = csv([{ ...row, name: ' =1+1', book: { author: '李,"月"\n秋' } }]);
    expect(result.startsWith('\uFEFF')).toBe(true);
    expect(result).toContain("' =1+1");
    expect(result).toContain('"李,""月""\n秋"');
});

test('同名同日多次借阅按流水定位，在借汇总按图书编号区分并导出完整流水', () => {
    const first = { ...row, book_id: 21, loan_id: 'BR1', number: 1, isreturnbook: 0 };
    const next = { ...first, loan_id: 'BR2' };
    const records = [first, next, { ...first, book_id: 22, loan_id: 'BR3' }];
    expect(matches(records, { target: next })).toEqual([next]);
    expect(matches(records, { target: { ...next, loan_id: 'BR4' } })).toEqual([]);
    const active = activeLoans(records);
    expect(activeBook(active, { key: 21 }).number).toBe(2);
    expect(activeBook(active, { key: 22 }).number).toBe(1);
    expect(activeBook(active, { key: 23, name: first.name })).toBeUndefined();
    expect(csv(records)).toContain('BR2');
    expect(charge({ ...first, overdue_days: 2 }, Date.now()).amount).toBe(2);
});

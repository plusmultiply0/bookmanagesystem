import { day } from './loanDates';

export function byDate(value, direction = 1) {
    return (a, b) => {
        const left = day(value(a)), right = day(value(b));
        if (left == null || right == null) return Number(left == null) - Number(right == null);
        return direction * (left - right);
    };
}

export function orderLoans(rows, order) {
    const due = byDate(row => row.shouldreturndate);
    const compare = {
        due, newest: byDate(row => row.borrowdate, -1), oldest: byDate(row => row.borrowdate),
        remaining: (a, b) => Number(!a.state.count) - Number(!b.state.count) || due(a, b),
    }[order];
    return compare ? [...rows].sort(compare) : rows;
}

export function orderBills(rows, order) {
    const orders = {
        amount: (a, b) => b.bill.amount - a.bill.amount, low: (a, b) => a.bill.amount - b.bill.amount,
        days: (a, b) => b.bill.days - a.bill.days, shortest: (a, b) => a.bill.days - b.bill.days,
    };
    const priority = row => Number(row.bill.paid) * 2 + Number(row.isreturnbook);
    return [...rows].sort(orders[order] || ((a, b) => priority(a) - priority(b)));
}

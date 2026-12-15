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

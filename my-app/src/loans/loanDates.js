const dayMs = 86400000;

export function day(value) {
    const parts = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(String(value));
    if (!parts) return null;
    const [, y, m, d] = parts.map(Number);
    const date = new Date(Date.UTC(y, m - 1, d));
    return date.getUTCMonth() === m - 1 && date.getUTCDate() === d
        ? date.getTime() / dayMs : null;
}

export function localDate(now) {
    return [now.getFullYear(), now.getMonth() + 1, now.getDate()]
        .map(part => String(part).padStart(2, '0')).join('-');
}

export function elapsed(from, to) {
    const start = day(from), end = day(to);
    return start == null || end == null || end < start ? null : end - start;
}

export function loanStatus(row, today) {
    const due = day(row.shouldreturndate);
    const left = due == null ? null : due - day(today);
    const count = Math.max(0, Number(row.borrownum) || 0);
    const pending = Number(row.ischecking) === 1 ? Math.max(0, Number(row.returnnum) || 0) : 0;
    const rejected = Number(row.ischecking) === -1;
    const kind = left == null ? 'unknown' : left < 0 ? 'late' : left <= 3 ? 'soon' : 'normal';
    const text = left == null ? '应还日期未知' : left < 0 ? '已逾期 ' + -left + ' 天'
        : left === 0 ? '今日到期' : '剩余 ' + left + ' 天';
    const duration = elapsed(row.borrowdate, row.shouldreturndate);
    const progress = duration ? Math.min(100, Math.max(0, 100 * (1 - left / duration))) : null;
    return { left, kind, count, pending, rejected, text, progress };
}

// 现有违约规则按借出后的实际时间计费，和日历上的应还提醒分别展示。
export function charge(row, now) {
    if (row.overdue_days != null) {
        const days = Number(row.overdue_days), count = Number(row.number);
        if (!Number.isInteger(days) || days < 0 || !Number.isInteger(count) || count < 1) return null;
        return { days, count, amount: days * count, paid: Number(row.ispayfine) === 1 };
    }
    const start = Number(row.borrowtimestamp);
    const end = row.returntimestamp ? Number(row.returntimestamp) : Number(row.isreturnbook) === 1 ? NaN : now;
    if (!start || !Number.isFinite(end) || end < start) return null;
    const days = Math.max(0, Math.round((end - start) / dayMs) - 31);
    const count = Number(row.number);
    if (!Number.isInteger(count) || count <= 0) return null;
    return { days, count, amount: days * count, paid: Number(row.ispayfine) === 1 };
}

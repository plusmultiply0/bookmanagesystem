import { day, elapsed, loanStatus, charge } from './loanDates';

test('归期按日历计算，覆盖月底、闰年和未知日期', () => {
    expect(elapsed('2024-02-28', '2024-03-01')).toBe(2);
    expect(elapsed('2025-02-29', '2025-03-01')).toBeNull();
    expect(day('')).toBeNull();
    const row = { borrowdate: '2025-01-31', shouldreturndate: '2025-02-28', borrownum: 2 };
    expect(loanStatus(row, '2025-02-25').kind).toBe('soon');
    expect(loanStatus(row, '2025-02-28').text).toBe('今日到期');
    expect(loanStatus(row, '2025-03-01')).toMatchObject({ left: -1, kind: 'late', progress: 100 });
    expect(loanStatus({}, '2025-03-01').progress).toBeNull();
});

test('保留原 31 天取整计费规则，停止在实际归还时点', () => {
    const start = Date.UTC(2025, 0, 31);
    const ms = 86400000;
    const row = { borrowtimestamp: String(start), number: 2 };
    expect(charge(row, start + 31 * ms).amount).toBe(0);
    expect(charge(row, start + 32 * ms).amount).toBe(2);
    expect(charge({ ...row, returntimestamp: start + 33 * ms }, start + 42 * ms).amount).toBe(4);
    expect(charge({ ...row, isreturnbook: 1 }, start + 42 * ms)).toBeNull();
});

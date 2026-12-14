import '@testing-library/jest-dom';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import ReadingJournal, { groupHistory } from './ReadingJournal';

const records = [
    { name: '山居', borrowdate: '2024-02-29' },
    { name: '海上', borrowdate: '2024-02-29' },
    { name: '夜航', borrowdate: '2024-02-12' },
    { name: '秋日', borrowdate: '2023-10-1' },
    { name: '坏日期', borrowdate: '2023-02-29' },
    { name: '无日期' },
];

function show(items = records) {
    const saved = [{ name: '春潮', savedOn: '2024-02-05' }, { name: '旧收藏' }];
    render(<MemoryRouter><ReadingJournal history={{ items }} saved={{ items: saved }} /></MemoryRouter>);
}

test('闰日、月末与同日多本按实际日期统计，不补造无效日期', () => {
    const years = groupHistory(records);
    expect(years.get(2024)[1].map(row => row.day)).toEqual([12, 29, 29]);
    expect(years.get(2023).flat()).toHaveLength(1);
    expect(groupHistory([{ borrowdate: '2025-04-31' }, { borrowdate: '2024-13-01' }]).size).toBe(0);
});

test('日历点选当天书目，可还原整月，年份切换时清除日期筛选', () => {
    show();
    const button = name => screen.getByRole('button', { name });
    expect(button('2 月借阅 3 次')).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(button('2 月 29 日借阅 2 次'));
    expect(screen.queryByText('夜航')).not.toBeInTheDocument();
    expect(screen.getAllByRole('listitem')).toHaveLength(2);
    fireEvent.click(button('查看整月'));
    expect(screen.getAllByRole('listitem')).toHaveLength(3);
    fireEvent.click(button('3 月借阅 0 次'));
    expect(screen.getByText('本月暂无借阅记录')).toBeVisible();
    fireEvent.change(screen.getByLabelText('统计年份'), { target: { value: '2023' } });
    expect(screen.getByText('秋日')).toBeVisible();
});

test('年报分别统计借阅次数、天数、月份和有日期的收藏', async () => {
    show();
    fireEvent.click(screen.getByRole('button', { name: '年度阅读报告' }));
    const report = within(await screen.findByRole('dialog'));
    expect(report.getByText('借阅次数').nextElementSibling).toHaveTextContent('3');
    expect(report.getByText('借阅天数').nextElementSibling).toHaveTextContent('2');
    expect(report.getByText('当年收藏').nextElementSibling).toHaveTextContent('1');
    expect(report.getByText(/1 本收藏没有日期/)).toBeVisible();
    expect(report.getByText(/2 月 12 日/)).toBeVisible();
});

test('只有收藏日期也能打开年度报告，无借阅时不绘制虚假的趋势', async () => {
    show([]);
    expect(screen.queryByLabelText('月度借阅趋势')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '年度阅读报告' }));
    expect(await screen.findByText(/本年没有可统计的借阅记录/)).toBeVisible();
});

test('长书单按整条收起，切换月份后恢复四条预览', () => {
    show(Array.from({ length: 6 }, (_, i) => ({ name: '书目' + i, borrowdate: '2024-01-12' })));
    expect(screen.getAllByRole('listitem')).toHaveLength(4);
    fireEvent.click(screen.getByText('查看全部 6 条'));
    expect(screen.getAllByRole('listitem')).toHaveLength(6);
    fireEvent.click(screen.getByRole('button', { name: '2 月借阅 0 次' }));
    fireEvent.click(screen.getByRole('button', { name: '1 月借阅 6 次' }));
    expect(screen.getAllByRole('listitem')).toHaveLength(4);
});

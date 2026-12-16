import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { memberApi } from '../api/session';
import { Stock, Overdue } from './Operations';
import CatalogBatch from './CatalogBatch';
import { parseBooks } from './bookFiles';
import Notifications from '../member/Notifications';

jest.mock('../api/session', () => ({ memberApi: { get: jest.fn(), post: jest.fn() } }));

beforeAll(() => {
    const style = window.getComputedStyle;
    window.getComputedStyle = node => style(node);
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
});
beforeEach(() => {
    localStorage.clear();
    memberApi.post.mockReset().mockResolvedValue({ data: { msg: '成功' } });
    memberApi.get.mockReset();
});
const row = { name: '围城', number: 2, total: 4, pending: 1, borrowed: 1, isbn: '123', book_id: 15, level: 'low',
    username: '读者甲', id: 5, loan_id: 'BR1', version: 2, days: 5, due: '2026-01-01' };
const data = { items: [row], stats: { threshold: 4, low: 1, empty: 0, overdue: 1 }, total: 1, pages: 1, page: 1 };

test('库存调整提交原库存和增减原因', async () => {
    memberApi.get.mockResolvedValue({ data });
    render(<Stock source="live" revision={1} />);
    fireEvent.click(await screen.findByText('调整库存'));
    fireEvent.change(screen.getByLabelText('调整原因'), { target: { value: '报损' } });
    fireEvent.click(screen.getByText('确认调整'));
    await waitFor(() => expect(memberApi.post).toHaveBeenCalledWith('/api/admin/stock-adjust',
        expect.objectContaining({ book_id: 15, expected: 2, delta: -1, reason: '报损' })));
});

test('批量催还在确认之前不发请求，跳过今日已提醒记录', async () => {
    memberApi.get.mockResolvedValue({ data: { ...data, items: [row, { ...row, id: 6, loan_id: 'BR2', blocked: '今日已提醒' }] } });
    render(<Overdue source="live" revision={1} />);
    fireEvent.click(await screen.findByLabelText('选择本页可催还借阅'));
    fireEvent.click(screen.getByText(/批量催还/));
    expect(memberApi.post).not.toHaveBeenCalled();
    fireEvent.click(await screen.findByText('确认发送'));
    expect(memberApi.post).toHaveBeenCalledWith('/api/admin/remind', { source: 'live', loans: [{ loan_id: 'BR1', version: 2 }] });
});

test('模拟批次只读', async () => {
    memberApi.get.mockResolvedValue({ data });
    render(<Overdue source="sample" revision={1} />);
    await screen.findByText('读者甲');
    expect(screen.queryByText('催还')).toBeNull();
    expect(screen.queryByText(/批量催还/)).toBeNull();
});

test('导入预览同名版本默认未选中', async () => {
    memberApi.post.mockResolvedValue({ data: { token: '1', items: [{ ...row, status: 'edition', position: 1 }] } });
    render(<CatalogBatch selected={[]} filters={{}} done={jest.fn()} />);
    fireEvent.click(screen.getByText('批量导入'));
    fireEvent.change(await screen.findByLabelText(/书目文件/), { target: { files: [
        { name: 'books.json', size: 100, text: async () => JSON.stringify([row]) },
    ] } });
    fireEvent.click(screen.getByText('预览并校验'));
    expect(await screen.findByText('确认入馆 0 种')).toBeDisabled();
    fireEvent.click(screen.getByLabelText('确认为另一版本'));
    expect(screen.getByText('确认入馆 1 种')).toBeEnabled();
    expect(memberApi.post).toHaveBeenCalledTimes(1);
});

test('UTF-8 CSV 和 Excel 保留 ISBN、日期、库存与带逗号的书名', async () => {
    const text = '书名,ISBN,作者,可借库存,出版日期\n"你好,世界",9787213046322,甲,0,2020-01-02';
    const csv = await parseBooks({ name: '书.csv', text: async () => text });
    expect(csv[0]).toMatchObject({ name: '你好,世界', isbn: '9787213046322', number: '0', pubdate: '2020-01-02' });
    const { utils, write } = await import('xlsx');
    const wb = utils.book_new();
    const sheet = utils.aoa_to_sheet([['书名', 'ISBN', '作者', '可借库存', '出版日期'],
        ['你好,世界', 9787213046322, '甲', 0, new Date(2020, 0, 2)], ['另一册', 9787535486707, '乙', 1, 2020],
        ['第三册', 9787536490475, '丙', 2, 43832]]);
    sheet.E4.z = 'yyyy-mm-dd';
    utils.book_append_sheet(wb, sheet, '测试');
    const xlsx = await parseBooks({ name: '书.xlsx', arrayBuffer: async () => write(wb, { type: 'array' }) });
    expect(xlsx[0]).toEqual(csv[0]);
    expect(xlsx[1].pubdate).toBe('2020');
    expect(xlsx[2].pubdate).toBe('2020-01-02');
});

test('读者可以读取自己的站内消息并标记已读', async () => {
    memberApi.get.mockResolvedValue({ data: { ...data, unread: 1, items: [{ ...row, created_at: '2026-01-06T12:00:00' }] } });
    render(<MemoryRouter><Notifications /></MemoryRouter>);
    fireEvent.click(screen.getByTitle('站内通知'));
    await screen.findByText(/《围城》/);
    fireEvent.click(screen.getByText('标为已读'));
    expect(memberApi.post).toHaveBeenCalledWith('/api/notifications/read', { source: 'live', id: 5 });
});

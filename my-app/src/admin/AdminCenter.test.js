import '@testing-library/jest-dom';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { memberApi } from '../api/session';
import AdminCenter from './AdminCenter';

jest.mock('../api/session', () => ({ memberApi: { get: jest.fn(), post: jest.fn() } }));
jest.mock('../utils/logout', () => jest.fn());

const reader = {
    username: '书友', latest: '2026-12-10', borrowed: 1, active: 1, pending: 0, overdue: 0, collected: 0,
    tags: [['文学', 1]], loans: [{ name: '围城', status: 'open', start: '2026-12-10' }],
    recent: [{ name: '围城', time: '2026-12-10', action: '借出' }], saved: [],
};
beforeAll(() => {
    window.scrollTo = jest.fn();
    const style = window.getComputedStyle;
    window.getComputedStyle = node => style(node);
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
});
beforeEach(() => {
    localStorage.clear();
    localStorage.setItem('loggedUser', '馆员');
    localStorage.setItem('admin', 'true');
    memberApi.get.mockReset().mockImplementation(async url => {
        if (url.includes('overview')) return { data: {
            asOf: '2026-12-14', readers: url.includes('sample') ? 500 : 7,
            counts: { active: 1, month: 1 }, trend: { '2026-12': { borrow: 1 } },
            gender: {}, hotLoans: [{ name: '围城', isbn: '9787030000001', count: 1,
                book_id: url.includes('sample') ? undefined : 12 }], hotSaved: [],
        } };
        if (url.includes('/books?')) return { data: {
            stats: { books: 840, available: 6927, low: 131, empty: 0, pending: 4 },
            items: [{ name: '明朝那些事儿2', author: '当年明月', isbn: '9787213046322', book_id: 79, number: 2, type: '历史' }],
            categories: ['历史'], total: 840, pages: 84, page: 1,
        } };
        if (url.includes('/book?')) return { data: { name: '明朝那些事儿2', book_id: 79, isbn: '9787213046322',
            author: '当年明月', number: 2, type: '历史', intro: '明代通史', borrowed: 8, collected: 3 } };
        if (url.includes('readers?')) return { data: { items: [reader], page: 1, pages: 1, total: 1 } };
        return { data: reader };
    });
});

function open(path = '/home/admin') {
    render(<MemoryRouter initialEntries={[path]}>
        <Routes>
            <Route path="/home/admin" element={<AdminCenter page="overview" />} />
            <Route path="/home/bookManage" element={<AdminCenter page="catalog" />} />
            <Route path="/home/readerManage" element={<AdminCenter page="readers" />} />
        </Routes>
    </MemoryRouter>);
}

test('普通读者不能加载管理数据', () => {
    localStorage.removeItem('admin');
    open();
    expect(screen.getByText('需要管理员权限')).toBeVisible();
    expect(memberApi.get).not.toHaveBeenCalled();
});

test('切换模拟批次后从概览进入只读读者详情', async () => {
    open();
    await screen.findByText('7');
    expect(screen.getByRole('link', { name: /围城/ })).toHaveAttribute('href', '/home/readerManage?source=live&tab=loans&book_id=12');
    await act(async () => {
        fireEvent.change(screen.getByLabelText('数据来源'), { target: { value: 'sample' } });
    });
    await screen.findByText('500');
    expect(screen.getByRole('link', { name: /围城/ })).toHaveAttribute('href', '/home/readerManage?source=sample&tab=loans&isbn=9787030000001');
    const overdue = screen.getByRole('link', { name: /逾期未还/ });
    expect(overdue).toHaveAttribute('href', '/home/readerManage?source=sample&status=overdue');
    fireEvent.click(overdue, { button: 0 });
    await waitFor(() => expect(memberApi.get.mock.calls.map(([url]) => url)).toContainEqual(
        expect.stringContaining('/api/admin/readers?source=sample')), { timeout: 3500 });
    fireEvent.click(await screen.findByText('查看详情'));
    expect(await screen.findByText('围城')).toBeInTheDocument();
    expect(screen.queryByText('编辑资料')).toBeNull();
    fireEvent.click(screen.getByText('最近动态'));
    expect(screen.getByText('借出')).toBeInTheDocument();
    expect(memberApi.get.mock.calls.some(([url]) => url.includes('status=overdue') && url.includes('source=sample'))).toBe(true);
});

test('馆藏管理可筛选分页，详情指向该版本的借阅记录', async () => {
    open('/home/bookManage');
    await screen.findByText('明朝那些事儿2');
    fireEvent.change(screen.getByLabelText('库存状态'), { target: { value: 'low' } });
    fireEvent.click(await screen.findByLabelText('下一页'));
    fireEvent.click(await screen.findByText('详情'));
    await screen.findByText('明代通史');
    expect(screen.getByRole('link', { name: /累计借阅/ })).toHaveAttribute('href', '/home/readerManage?source=live&book_id=79&tab=loans');
    expect(memberApi.get.mock.calls.some(([url]) => url.includes('stock=low') && url.includes('page=2'))).toBe(true);
});

test('模拟馆藏不提供写入操作', async () => {
    open('/home/bookManage?source=sample');
    await screen.findByText('明朝那些事儿2');
    expect(screen.queryByText('新增图书')).toBeNull();
    expect(screen.queryByText('编辑')).toBeNull();
    expect(screen.queryByText('删除')).toBeNull();
    fireEvent.click(screen.getByText('详情'));
    await screen.findByText('明代通史');
    expect(screen.queryByText('编辑图书')).toBeNull();
    expect(memberApi.get.mock.calls.some(([url]) => url.includes('source=sample&isbn=9787213046322'))).toBe(true);
});

test('名册可搜索，日常库的在借读者可编辑但不可删除', async () => {
    open('/home/readerManage');
    fireEvent.change(screen.getByLabelText('搜索记录'), { target: { value: 'abc' } });
    fireEvent.click(screen.getByText('搜索'));
    await waitFor(() => expect(memberApi.get.mock.calls.some(([url]) => url.includes('q=abc'))).toBe(true));
    fireEvent.click(await screen.findByText('查看详情'));
    expect(await screen.findByText('编辑资料')).toBeVisible();
    expect(screen.getByText('删除读者')).toBeDisabled();
});

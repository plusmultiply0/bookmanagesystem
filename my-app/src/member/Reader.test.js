import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import axios from 'axios';
import LibraryRoutes from '../LibraryRoutes';
import { loanDates } from './Loans';

jest.mock('axios', () => {
    const client = { get: jest.fn(), post: jest.fn() };
    return { ...client, create: () => client };
});

const book = { key: 7, name: '云山', isbn: '98', number: 2, type: '散文', value: 2 };
const last = { ...book, key: 8, name: '春潮', isbn: '99', number: 1 };
const auth = { headers: { Authorization: 'Bearer test-token' } };

beforeAll(() => {
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
    const original = window.getComputedStyle;
    window.getComputedStyle = element => original(element);
});

beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
    localStorage.setItem('loggedUser', '读者甲');
    localStorage.setItem('loggedToken', 'test-token');
    axios.get.mockReset();
    axios.post.mockReset().mockResolvedValue({ data: { number: 1 } });
});

async function visit({ path = '/home/bookList', entries = {}, books = [book, last] } = {}) {
    axios.get.mockImplementation(async url => {
        if (url === '/api/notifications?count=1') return { data: { unread: 0 } };
        const value = entries[url];
        if (typeof value === 'function') return { data: value() };
        if (value) return { data: value };
        return { data: url === '/bookdata' ? books : [] };
    });
    render(<MemoryRouter initialEntries={[path]}><LibraryRoutes /></MemoryRouter>);
    await screen.findByText('云山');
}

const getButton = (scope, name) => within(scope).getByRole('button', { name });
const firstCard = () => screen.getAllByRole('article')[0];

test('收藏读取一次，与详情同步，取消成功才更新，失败后可重试', async () => {
    await visit({ entries: { '/collectdata': [book] } });
    expect(axios.get.mock.calls.filter(([url]) => url === '/collectdata')).toHaveLength(1);
    expect(axios.get.mock.calls.filter(([url]) => url === '/defaultdata')).toHaveLength(1);
    expect(getButton(firstCard(), '取消收藏')).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(getButton(firstCard(), '查看《云山》详情'));
    const dialog = await screen.findByRole('dialog');
    axios.post.mockRejectedValueOnce(new Error('offline'));
    fireEvent.click(getButton(dialog, '取消收藏'));
    await screen.findByText('收藏状态更新失败，请重试');
    expect(getButton(firstCard(), '取消收藏')).toBeEnabled();
    fireEvent.click(getButton(dialog, '取消收藏'));
    await waitFor(() => expect(getButton(firstCard(), '收藏')).toBeEnabled());
    expect(axios.post).toHaveBeenCalledWith('/tocollect', { username: '读者甲', isbn: '98', isCollect: true }, auth);
    expect(getButton(dialog, '收藏')).toHaveAttribute('aria-pressed', 'false');
});

test('确认借阅只写一次，使用接口库存，保留筛选并显示再借', async () => {
    await visit();
    fireEvent.click(screen.getByRole('button', { name: '散文' }));
    fireEvent.click(getButton(firstCard(), '借阅'));
    expect(axios.post).not.toHaveBeenCalled();
    const dialog = await screen.findByRole('dialog');
    const confirm = getButton(dialog, '确认借阅');
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    await waitFor(() => expect(getButton(firstCard(), '再借')).toBeEnabled());
    expect(axios.post).toHaveBeenCalledTimes(1);
    expect(axios.post).toHaveBeenCalledWith('/toborrow', expect.objectContaining({
        borrowusr: '读者甲', name: '云山', book_id: 7, borrownum: 1, request_id: expect.any(String),
    }), auth);
    expect(within(firstCard()).getByText('仅剩 1 本')).toBeVisible();
    expect(screen.getByRole('button', { name: '散文' })).toHaveAttribute('aria-pressed', 'true');
});

test('库存冲突时同步已借完，仍能查看详情与收藏', async () => {
    await visit();
    axios.post.mockRejectedValueOnce({ response: { status: 409, data: { number: 0 } } });
    fireEvent.click(getButton(firstCard(), '借阅'));
    fireEvent.click(getButton(await screen.findByRole('dialog'), '确认借阅'));
    await within(firstCard()).findByText('已借完');
    expect(getButton(firstCard(), '不可借')).toBeDisabled();
    expect(getButton(firstCard(), '收藏')).toBeEnabled();
    expect(getButton(firstCard(), '查看《云山》详情')).toBeEnabled();
});

test('违约记录无法加载时允许重试，逾期未归还时不提交借阅', async () => {
    const read = jest.fn().mockImplementationOnce(() => { throw new Error('offline'); })
        .mockReturnValue([{ name: '旧书', borrowtimestamp: 1, isreturnbook: 0 }]);
    await visit({ entries: { '/defaultdata': read } });
    expect(getButton(firstCard(), '借阅')).toBeDisabled();
    fireEvent.click(screen.getByText('重新加载借阅记录'));
    await waitFor(() => expect(getButton(firstCard(), '借阅')).toBeEnabled());
    fireEvent.click(getButton(firstCard(), '借阅'));
    expect(await screen.findByRole('link', { name: /查看图书违约记录/ })).toHaveAttribute('href', '/home/defaultRecord');
    expect(axios.post).not.toHaveBeenCalled();
});

test('收藏榜写入后仅更新当前榜单，切换榜单仍显示真实收藏状态', async () => {
    const load = jest.fn().mockReturnValueOnce([book]).mockReturnValue([{ ...book, value: 3 }]);
    await visit({ path: '/home/hotRanking?tab=collect', entries: {
        '/hotcollectdata': load, '/newbookrecommenddata': [book],
    } });
    fireEvent.click(getButton(firstCard(), '收藏'));
    await waitFor(() => expect(load).toHaveBeenCalledTimes(2));
    expect(await screen.findByText('3')).toBeVisible();
    expect(axios.get.mock.calls.some(([url]) => url === '/hotborrowdata')).toBe(false);
    fireEvent.click(screen.getByText('新书速递'));
    await screen.findByText('新入馆');
    expect(getButton(firstCard(), '取消收藏')).toBeEnabled();
});

test('账号隔离最近搜索，管理员可访问审核入口', async () => {
    sessionStorage.setItem('catalog.recent.name', '["访客词条"]');
    localStorage.setItem('admin', 'true');
    await visit();
    expect(screen.queryByText('访客词条')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /读者甲/ }));
    expect(await screen.findByRole('link', { name: '信息审核' })).toHaveAttribute('href', '/home/infoCheck');
});

test('新流水均按 30 天预估到期日，覆盖跨年、月底与闰年', () => {
    expect(loanDates(new Date(2026, 11, 31)).shouldreturndate).toBe('2027-01-30');
    expect(loanDates(new Date(2026, 0, 31)).shouldreturndate).toBe('2026-03-02');
    expect(loanDates(new Date(2024, 0, 31)).shouldreturndate).toBe('2024-03-01');
});

test('只在当前书目内筛选个人收藏和在借记录，已归还记录不再显示', async () => {
    await visit({ entries: {
        '/collectdata': [last],
        '/defaultdata': [
            { name: '云山', isreturnbook: 0, number: 1, borrowtimestamp: Date.now() },
            { name: '春潮', isreturnbook: 1, number: 1 },
        ],
    } });
    const filter = screen.getByLabelText('馆藏状态');
    fireEvent.change(filter, { target: { value: 'saved' } });
    expect(screen.getAllByRole('article')).toHaveLength(1);
    expect(firstCard()).toHaveTextContent('春潮');
    fireEvent.change(filter, { target: { value: 'borrowed' } });
    expect(screen.getAllByRole('article')).toHaveLength(1);
    expect(firstCard()).toHaveTextContent('云山');
    expect(getButton(firstCard(), '再借')).toBeEnabled();
});

test('详情借阅时按 Esc 只关闭确认框，结果未知时不重复发起请求', async () => {
    await visit();
    fireEvent.click(getButton(firstCard(), '查看《云山》详情'));
    const detail = await screen.findByRole('dialog');
    const borrow = getButton(detail, '借阅');
    fireEvent.click(borrow);
    fireEvent.keyDown(borrow, { key: 'Escape', keyCode: 27 });
    await waitFor(() => expect(screen.getAllByRole('dialog')).toHaveLength(1));
    expect(detail).toBeVisible();
    expect(axios.post).not.toHaveBeenCalled();
    axios.post.mockRejectedValueOnce(new Error('timeout'));
    fireEvent.click(borrow);
    fireEvent.click(await screen.findByRole('button', { name: '确认借阅' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('避免重复借阅');
    expect(screen.queryByRole('button', { name: '确认借阅' })).toBeNull();
    expect(screen.getByRole('link', { name: /查看我的借阅/ })).toHaveAttribute('href', '/home/borrowList');
    expect(axios.post).toHaveBeenCalledTimes(1);
});

import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import axios from 'axios';
import PreviewRoutes from '../PreviewRoutes';
import { filterBooks, defaults } from './Filters';

jest.mock('axios', () => {
    const client = { get: jest.fn(), post: jest.fn() };
    return { ...client, create: () => client };
});

const books = [
    { key: 1, name: '秋雨', author: '林一', isbn: '1', type: '散文', number: 1, value: 12, pubdate: '2020-6' },
    { key: 2, name: '春风', author: '周二', isbn: '2', type: '诗集', number: 0, value: 8, pubdate: '2020-11' },
    { key: 3, name: '暮雪', author: '李三', isbn: '3', type: '诗集', number: 3, value: 5, pubdate: '2012' },
    { key: 4, name: '夏夜', author: '钱四', isbn: '4', type: '童话', number: 6, value: 3 },
];

beforeAll(() => {
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
    const original = window.getComputedStyle;
    window.getComputedStyle = element => original(element);
});

beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
    axios.get.mockReset().mockResolvedValue({ data: books });
});

function visit(path = '/preview/books') {
    return render(<MemoryRouter initialEntries={[path]}>
        <Routes><Route path="/preview/*" element={<PreviewRoutes />} /></Routes>
    </MemoryRouter>);
}

test('默认保留检索顺序，出版时间、入馆与库存排序不改动原数据', () => {
    const order = sort => filterBooks(books, { ...defaults, sort }).map(book => book.key);
    expect(order('date')).toEqual([2, 1, 3, 4]);
    expect(order('arrival')).toEqual([4, 3, 2, 1]);
    expect(order('stock')).toEqual([4, 3, 1, 2]);
    expect(order('')).toEqual([1, 2, 3, 4]);
});

test('筛选后切换列表并查看无库存书目，关闭详情仍保留筛选', async () => {
    visit();
    expect(screen.getByRole('link', { name: '馆藏浏览' })).toHaveAttribute('aria-current', 'page');
    fireEvent.click(await screen.findByRole('button', { name: '诗集' }));
    fireEvent.change(screen.getByLabelText('馆藏状态'), { target: { value: 'empty' } });
    fireEvent.click(screen.getByRole('button', { name: '列表' }));
    expect(localStorage.getItem('catalog.view')).toBe('list');
    expect(screen.getByRole('button', { name: '借阅' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: '查看《春风》详情' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('已借完')).toBeVisible();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Close' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByRole('button', { name: '诗集' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getAllByRole('article')).toHaveLength(1);
});

test('显示真实热度，短榜不补位，切换新书只请求对应接口', async () => {
    axios.get.mockResolvedValueOnce({ data: books }).mockResolvedValueOnce({ data: books.slice(0, 1) })
        .mockResolvedValueOnce({ data: books.slice(1) });
    visit('/preview/hotRanking');
    expect(await screen.findByText('12')).toBeVisible();
    expect(screen.getByText('04')).toBeVisible();
    expect(axios.get).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByText('热门收藏榜'));
    await waitFor(() => expect(screen.getAllByRole('article')).toHaveLength(1));
    expect(screen.queryByText('04')).not.toBeInTheDocument();
    fireEvent.click(screen.getByText('新书速递'));
    expect(await screen.findAllByText('新入馆')).toHaveLength(3);
    expect(axios.get.mock.calls.map(([url]) => url)).toEqual(['/hotborrowdata', '/hotcollectdata', '/newbookrecommenddata']);
});

test('榜单加载失败后可重试，换榜中断前一请求', async () => {
    axios.get.mockRejectedValueOnce(new Error('offline')).mockReturnValueOnce(new Promise(() => {}));
    visit('/preview/hotRanking?tab=collect');
    fireEvent.click(await screen.findByText('重试'));
    await waitFor(() => expect(axios.get).toHaveBeenCalledTimes(2));
    const { signal } = axios.get.mock.calls[1][1];
    fireEvent.click(screen.getByText('热门借阅榜'));
    expect(signal.aborted).toBe(true);
    expect(await screen.findByText('04')).toBeVisible();
});

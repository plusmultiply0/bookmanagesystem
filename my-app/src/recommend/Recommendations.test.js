import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import axios from 'axios';
import LibraryRoutes from '../LibraryRoutes';

jest.mock('axios', () => {
    const client = { get: jest.fn(), post: jest.fn() };
    return { ...client, create: () => client };
});

const book = { key: 1, name: '月下', type: '文学', number: 3, isbn: '123' };
const counts = [
    { type: '推理', value: 3 }, { type: '文学', value: 4 }, { type: '科幻', value: 2 },
    { type: '历史', value: 1 }, { type: '文学', value: 1 }, { type: '传记', value: 1 },
    { type: '散文', value: 1 }, { type: '', value: 5 }, { type: '其他', value: 0 },
];
const button = name => screen.getByRole('button', { name });
const calls = url => [...axios.get.mock.calls, ...axios.post.mock.calls].filter(args => args[0] === url);

beforeAll(() => {
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
    const original = window.getComputedStyle;
    window.getComputedStyle = element => original(element);
});

beforeEach(() => {
    localStorage.clear();
    localStorage.setItem('loggedUser', '读者甲');
    axios.get.mockReset();
    axios.post.mockReset().mockImplementation(async url => ({
        data: url === '/userrecommend' ? [book] : { number: 2 },
    }));
});

function visit(categories = counts) {
    axios.get.mockImplementation(async url => {
        if (url === '/userprofilealldata') {
            return { data: typeof categories === 'function' ? categories() : categories };
        }
        return { data: url === '/collectdata' ? [{ isbn: book.isbn }] : [] };
    });
    return render(<MemoryRouter initialEntries={['/home/userProfile']}><LibraryRoutes /></MemoryRouter>);
}

test('画像、图表和推荐共享一次统计，去掉空类别，排序取前三并显示推荐依据', async () => {
    visit();
    expect(await screen.findByText('你在「文学」有 5 条记录')).toBeVisible();
    expect(await screen.findByText('借阅与收藏共 13 次')).toBeVisible();
    expect(screen.getByText('38.5%')).toBeVisible();
    expect(within(screen.getByLabelText('偏好类别')).getAllByRole('listitem')
        .map(node => node.textContent)).toEqual(['文学', '推理', '科幻']);
    expect(calls('/userrecommend')[0][1]).toEqual({ tagarray: ['文学', '推理', '科幻'] });
    expect(calls('/userprofilealldata')).toHaveLength(1);
    expect(calls('/userprofile')).toHaveLength(0);
    fireEvent.click(button('查看全部 6 类'));
    expect(button('收起类别')).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(button('重新生成'));
    await waitFor(() => expect(calls('/userrecommend')).toHaveLength(2));
    expect(calls('/userprofilealldata')).toHaveLength(2);
});

test('新读者直接去馆藏或排行，不请求空书单', async () => {
    visit([]);
    expect(await screen.findByText('浏览馆藏')).toHaveAttribute('href', '/home/bookList');
    expect(screen.getAllByText('热门排行').at(-1)).toHaveAttribute('href', '/home/hotRanking');
    expect(screen.queryByText('阅读偏好词云')).not.toBeInTheDocument();
    expect(axios.post).not.toHaveBeenCalled();
});

test('类别加载失败可重试，推荐失败单独重试', async () => {
    const load = jest.fn().mockImplementationOnce(() => { throw new Error('offline'); }).mockReturnValue(counts);
    axios.post.mockRejectedValueOnce(new Error('offline'));
    visit(load);
    fireEvent.click(await screen.findByText('重新加载阅读画像'));
    fireEvent.click(await screen.findByText('重新加载推荐图书'));
    expect(await screen.findByText(book.name)).toBeVisible();
    expect(calls('/userprofilealldata')).toHaveLength(2);
    expect(calls('/userrecommend')).toHaveLength(2);
});

test('换一批期间禁用按钮，失败保留原书单，重试只刷新书架', async () => {
    visit();
    await screen.findByText(book.name);
    let rejectRequest;
    axios.post.mockImplementationOnce(() => new Promise((resolve, reject) => { rejectRequest = reject; }));
    fireEvent.click(button('换一批'));
    expect(button('加载中')).toBeDisabled();
    rejectRequest(new Error('offline'));
    expect(await screen.findByText(/换一批失败/)).toBeVisible();
    expect(screen.getByText(book.name)).toBeVisible();
    fireEvent.click(button('换一批'));
    expect(await screen.findByText(/与上一批相同/)).toBeVisible();
    axios.post.mockResolvedValueOnce({ data: [{ ...book, name: '春潮', key: 2 }] });
    fireEvent.click(button('换一批'));
    expect(await screen.findByText('春潮')).toBeVisible();
    expect(screen.queryByText(book.name)).not.toBeInTheDocument();
    expect(calls('/userprofilealldata')).toHaveLength(1);
});

test('详情同步收藏和库存，Esc 优先关闭借阅确认，操作后不自动换书', async () => {
    visit();
    const card = within(await screen.findByRole('article'));
    fireEvent.click(card.getByText('详情'));
    const detail = within(await screen.findByRole('dialog'));
    fireEvent.click(detail.getByRole('button', { name: '取消收藏' }));
    await waitFor(() => expect(card.getByRole('button', { name: '收藏' })).toBeEnabled());
    fireEvent.click(detail.getByText('借阅'));
    await screen.findByRole('button', { name: '确认借阅' });
    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.getAllByRole('dialog')).toHaveLength(1));
    expect(screen.getByText('图书详情')).toBeVisible();
    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    fireEvent.click(card.getByText('借阅'));
    fireEvent.click(await screen.findByRole('button', { name: '确认借阅' }));
    expect(await card.findByText('可借 2 本')).toBeVisible();
    expect(card.getByText('再借')).toBeEnabled();
    expect(screen.getByText(/借阅或收藏有更新/)).toBeVisible();
    expect(calls('/userrecommend')).toHaveLength(1);
});

test('离开页面时取消在途的推荐请求', async () => {
    axios.post.mockImplementation(() => new Promise(() => {}));
    const { unmount } = visit();
    await waitFor(() => expect(calls('/userrecommend')).toHaveLength(1));
    const { signal } = calls('/userrecommend')[0][2];
    unmount();
    expect(signal.aborted).toBe(true);
});

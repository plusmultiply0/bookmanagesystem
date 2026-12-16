import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import axios from 'axios';
import LibraryRoutes from '../LibraryRoutes';

jest.mock('axios', () => {
    const client = { get: jest.fn(), post: jest.fn() };
    return { ...client, create: () => client };
});

beforeAll(() => {
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
    const original = window.getComputedStyle;
    window.getComputedStyle = element => original(element);
});

const book = { name: '一卷江南', author: '陈舟', isbn: '123', key: 8, type: '文学', number: 1,
    publish: '云山出版社', savedOn: '2026-03-15', price: '28.00' };
const other = { ...book, name: '春山', author: '林秋', isbn: '456', key: 9, number: 0, savedOn: null };
const button = name => screen.getByRole('button', { name });
const auth = { headers: { Authorization: 'Bearer test-token' } };
function card(title) {
    const heading = screen.getByRole('heading', { name: title, level: 3 });
    return within(heading.closest('article'));
}

function visit(books, loans = [], path = '/home/collectList') {
    localStorage.clear();
    localStorage.setItem('loggedUser', '林知秋');
    localStorage.setItem('loggedToken', 'test-token');
    axios.post.mockReset().mockResolvedValue({ data: { number: 0 } });
    axios.get.mockReset().mockImplementation(async url => {
        if (url === '/api/notifications?count=1') return { data: { unread: 0 } };
        if (url === '/collectdata') return { data: typeof books === 'function' ? books() : books };
        return { data: url === '/bookdata' ? [book] : loans };
    });
    render(<MemoryRouter initialEntries={[path]}><LibraryRoutes /></MemoryRouter>);
}

test('收藏从账号读取一次，详情借阅后封面、库存、统计和在借状态同步', async () => {
    visit([book, other]);
    await screen.findByText('一卷江南', {}, { timeout: 8000 });
    expect(axios.get.mock.calls.filter(([path]) => path === '/collectdata')).toHaveLength(1);
    expect(screen.getByText('收藏日期未知')).toBeVisible();
    expect(screen.getByLabelText('收藏概览')).toHaveTextContent('全部收藏2本当前可借1本已借完1本图书分类1类');
    expect(card('春山').getByRole('button', { name: '不可借' })).toBeDisabled();
    fireEvent.click(button('查看《一卷江南》详情'));
    const detail = within(await screen.findByRole('dialog'));
    expect(detail.getByText('2026-03-15')).toBeVisible();
    fireEvent.click(detail.getByRole('button', { name: '借阅' }));
    fireEvent.click(await screen.findByRole('button', { name: '确认借阅' }));
    await waitFor(() => expect(card('一卷江南').getByText('在借')).toBeVisible());
    expect(card('一卷江南').getByText('已借完')).toBeVisible();
    expect(screen.getByLabelText('收藏概览')).toHaveTextContent('当前可借0本已借完2本');
    expect(axios.post).toHaveBeenCalledWith('/toborrow', expect.objectContaining({ borrowusr: '林知秋', name: book.name }), auth);
});

test('取消失败保留收藏，重试成功后原地移除并更新统计', async () => {
    visit([book, other]);
    await screen.findByText(book.name);
    axios.post.mockRejectedValueOnce(new Error('offline'));
    const remove = card(book.name).getByRole('button', { name: '取消收藏' });
    fireEvent.click(remove);
    await screen.findByText('收藏状态更新失败，请重试');
    fireEvent.click(remove);
    await waitFor(() => expect(screen.queryByText(book.name)).toBeNull());
    expect(screen.getByLabelText('收藏概览')).toHaveTextContent('全部收藏1本');
    expect(axios.post).toHaveBeenCalledWith('/tocollect', { username: '林知秋', isbn: book.isbn, isCollect: true }, auth);
    expect(axios.get.mock.calls.filter(([url]) => url === '/collectdata')).toHaveLength(1);
});

test('从馆藏新增后进入收藏书架，读取真实日期而非显示缺失书目', async () => {
    const load = jest.fn().mockReturnValueOnce([]).mockReturnValue([book]);
    visit(load, [], '/home/bookList');
    await screen.findByText(book.name);
    fireEvent.click(card(book.name).getByRole('button', { name: '收藏' }));
    await screen.findByText('已加入我的收藏');
    fireEvent.click(screen.getByRole('link', { name: '我的收藏' }));
    expect(await screen.findByText(/2026-03-15 收藏/)).toBeVisible();
    expect(load).toHaveBeenCalledTimes(2);
});

test('按所选字段即时搜索，切换列表及取消收藏均保留条件', async () => {
    visit([book, { ...other, author: null }]);
    await screen.findByText(book.name);
    const search = screen.getByRole('searchbox');
    fireEvent.change(screen.getByLabelText('搜索字段'), { target: { value: 'author' } });
    fireEvent.change(search, { target: { value: ' 陈舟 ' } });
    expect(screen.getAllByRole('article')).toHaveLength(1);
    fireEvent.click(button('列表'));
    expect(screen.getByText(/ISBN 123/)).toBeVisible();
    fireEvent.click(button('取消收藏'));
    await waitFor(() => expect(screen.queryByRole('article')).toBeNull());
    expect(search).toHaveValue(' 陈舟 ');
    expect(button('导出结果')).toBeDisabled();
    expect(screen.getByLabelText('收藏概览')).toHaveTextContent('全部收藏1本');
});

test('网络故障不误报空书架，重试后提供浏览入口', async () => {
    const load = jest.fn().mockImplementationOnce(() => { throw new Error('offline'); }).mockReturnValue([]);
    visit(load);
    expect(await screen.findByText(/暂时无法加载收藏/)).toBeVisible();
    expect(screen.queryByText('书架还是空的')).toBeNull();
    fireEvent.click(button(/重试/));
    expect(await screen.findByText('书架还是空的')).toBeVisible();
    expect(screen.getByRole('link', { name: /浏览馆藏/ })).toHaveAttribute('href', '/home/bookList');
});

test('未知库存不会被计入已借完，空结果可恢复，缺封面时使用书名占位', async () => {
    visit([{ ...book, number: null }]);
    await screen.findByText('库存未知');
    expect(screen.getByLabelText('收藏概览')).toHaveTextContent('当前可借0本已借完0本');
    fireEvent.error(screen.getByAltText(book.name));
    expect(screen.queryByAltText(book.name)).toBeNull();
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: '不匹配' } });
    fireEvent.click(button('重置筛选'));
    expect(screen.getByText('库存未知')).toBeVisible();
});

test('分类、在借筛选与排序相互独立，视图和顺序保留在当前账号', async () => {
    visit([book, { ...other, type: '历史' }], [{ name: other.name, isreturnbook: 0 }]);
    await screen.findByText(book.name, {}, { timeout: 10000 });
    fireEvent.click(button('在借'));
    expect(screen.getAllByRole('article')).toHaveLength(1);
    expect(card(other.name).getByText('已借完')).toBeVisible();
    fireEvent.change(screen.getByLabelText('图书分类'), { target: { value: '文学' } });
    fireEvent.click(button('重置筛选'));
    expect(screen.getAllByRole('article')).toHaveLength(2);
    fireEvent.change(screen.getByLabelText('收藏排序'), { target: { value: 'title' } });
    fireEvent.click(button('列表'));
    expect(screen.getAllByRole('article')[0]).toHaveTextContent('春山');
    expect(JSON.parse(localStorage.getItem('shelf.view.林知秋'))).toEqual({ grid: false, order: 'title' });
});

test('筛选范围改变时清空已选项，批量取消需确认，失败不丢失选择', async () => {
    visit([book, other]);
    await screen.findByText(book.name);
    fireEvent.click(button('批量管理'));
    fireEvent.click(screen.getByLabelText('本页全选'));
    fireEvent.click(button('可借'));
    expect(screen.getByLabelText('本页全选')).not.toBeChecked();
    expect(button('导出所选')).toBeDisabled();
    fireEvent.click(button('全部'));
    fireEvent.click(screen.getByLabelText('选择《春山》'));
    expect(screen.getByLabelText('本页全选')).toBePartiallyChecked();
    fireEvent.change(screen.getByLabelText('收藏排序'), { target: { value: 'title' } });
    expect(screen.getByLabelText('选择《春山》')).toBeChecked();
    fireEvent.click(button('列表'));
    expect(screen.getByLabelText('选择《春山》')).toBeChecked();
    fireEvent.click(button('取消所选收藏'));
    expect(axios.post).not.toHaveBeenCalled();
    axios.post.mockRejectedValueOnce(new Error('offline'));
    fireEvent.click(await screen.findByRole('button', { name: '确认取消' }));
    expect(await screen.findByText('收藏状态更新失败，请重试')).toBeVisible();
    expect(screen.getByLabelText('选择《春山》')).toBeChecked();
    expect(axios.post).toHaveBeenCalledWith('/tocollect', { username: '林知秋', isbns: ['456'], isCollect: true }, auth);
});

test('批量取消最后一批后可撤销，恢复原日期和未知日期，不重复读取收藏', async () => {
    visit([book, other]);
    await screen.findByText(book.name);
    axios.post.mockResolvedValueOnce({ data: { undoToken: 'receipt' } })
        .mockResolvedValueOnce({ data: { restored: { '123': book.savedOn, '456': null } } });
    fireEvent.click(button('批量管理'));
    fireEvent.click(screen.getByLabelText('本页全选'));
    fireEvent.click(button('取消所选收藏'));
    fireEvent.click(await screen.findByRole('button', { name: '确认取消' }));
    await screen.findByText('书架还是空的');
    fireEvent.click(await screen.findByRole('button', { name: '撤销' }, { timeout: 5000 }));
    expect(await screen.findByText('收藏日期未知')).toBeVisible();
    expect(card(book.name).getByText(/2026-03-15 收藏/)).toBeVisible();
    expect(axios.post).toHaveBeenLastCalledWith('/tocollect', { username: '林知秋', undoToken: 'receipt' }, auth);
    expect(axios.get.mock.calls.filter(([url]) => url === '/collectdata')).toHaveLength(1);
});

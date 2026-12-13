import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import axios from 'axios';
import { BookPreview } from './beforeLogin';
import { BookList } from './bookdata';

jest.mock('axios', () => {
    const client = { get: jest.fn(), post: jest.fn() };
    return { ...client, create: () => client };
});

const hit = { key: 16, name: '三体Ⅱ', author: '刘慈欣', isbn: '123456', number: 3, score: 0.55 };
const query = '人类与外星文明';
const semanticUrl = '/api/books/semantic-search';

beforeAll(() => {
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
    // jsdom 不支持 Ant Design 测量滚动条时传入的伪元素参数。
    const getStyle = window.getComputedStyle;
    window.getComputedStyle = element => getStyle(element);
});

beforeEach(() => {
    axios.get.mockImplementation(async url => ({ data: url === semanticUrl ? [hit] : [] }));
});

async function enterQuery() {
    await screen.findByText('暂无图书');
    fireEvent.click(screen.getByRole('radio', { name: 'AI 语义搜索' }));
    const input = screen.getByLabelText('搜索图书');
    fireEvent.change(input, { target: { value: query } });
    expect(axios.get).toHaveBeenCalledTimes(1);
    return input;
}

test('登录后的图书列表按回车提交语义查询，表格显示书名与最新库存', async () => {
    render(<BookList />);
    expect(screen.getByRole('combobox', { name: '搜索字段' })).toBeInTheDocument();
    const input = await enterQuery();
    expect(screen.queryByLabelText('搜索字段')).not.toBeInTheDocument();
    fireEvent.keyDown(input, { key: 'Enter', keyCode: 13 });
    expect(axios.get).toHaveBeenCalledWith(semanticUrl, {
        params: { q: query, top_k: 10 }, signal: expect.anything(), timeout: 60000,
    });
    const row = await screen.findByRole('row', { name: /三体Ⅱ/ });
    expect(within(row).getByText('3')).toBeInTheDocument();
    expect(within(row).getByText(hit.author)).toBeInTheDocument();
});

test.each([/借\s*阅/, /收\s*藏/])('访客点击搜索后展示图书卡片，%s 仍要求登录', async action => {
    render(
        <MemoryRouter>
            <Routes>
                <Route path="/" element={<BookPreview />} />
                <Route path="/login" element={<h1>登录页面</h1>} />
            </Routes>
        </MemoryRouter>
    );
    await enterQuery();
    fireEvent.click(screen.getByRole('button', { name: /搜\s*索/ }));
    expect(await screen.findByAltText(hit.name)).toHaveAttribute('src', expect.stringContaining(hit.isbn));
    fireEvent.click(screen.getByRole('button', { name: action }));
    expect(await screen.findByText('收藏或借阅前请先登录！')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '去登录' }));
    expect(await screen.findByText('登录页面')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText('去登录')).not.toBeInTheDocument());
    expect(axios.post).not.toHaveBeenCalled();
});

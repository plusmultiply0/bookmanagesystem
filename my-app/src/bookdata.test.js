import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import axios from 'axios';
import { BookPreview } from './beforeLogin';
import { BookList } from './bookdata';
import ReaderFrame from './member/ReaderFrame';
import LibrarySearch from './components/LibrarySearch';
import { streamQuestion } from './api/chat';

jest.mock('./api/chat', () => ({
    streamQuestion: jest.fn(), currentChat: () => null, saveChat: jest.fn(),
}));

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
    localStorage.clear();
    sessionStorage.clear();
    axios.get.mockImplementation(async url => ({ data: url === semanticUrl ? [hit] : [] }));
});

async function enterQuery() {
    await screen.findByText('暂无图书');
    fireEvent.click(screen.getByRole('radio', { name: 'AI 语义搜索' }));
    const input = screen.getByLabelText('搜索图书');
    fireEvent.change(input, { target: { value: query } });
    expect(axios.get.mock.calls.filter(([url]) => url === '/bookdata')).toHaveLength(1);
    return input;
}

function renderReader() {
    localStorage.setItem('loggedUser', '读者甲');
    render(<MemoryRouter initialEntries={['/home/bookList']}>
        <Routes><Route element={<ReaderFrame />}>
            <Route path="/home/bookList" element={<BookList />} />
        </Route></Routes>
    </MemoryRouter>);
}

test('登录后的馆藏按回车提交语义查询，书架显示书名与最新库存', async () => {
    renderReader();
    expect(screen.getByRole('combobox', { name: '搜索字段' })).toBeInTheDocument();
    const input = await enterQuery();
    expect(input).toHaveValue(query);
    expect(screen.queryByLabelText('搜索字段')).not.toBeInTheDocument();
    fireEvent.submit(screen.getByRole('search'));
    expect(axios.get).toHaveBeenCalledWith(semanticUrl, {
        params: { q: query, top_k: 10 }, signal: expect.anything(), timeout: 60000,
    });
    const row = await screen.findByRole('article');
    expect(within(row).getByText(hit.name)).toBeInTheDocument();
    expect(within(row).getByText('可借 3 本')).toBeInTheDocument();
    expect(within(row).getByText(hit.author)).toBeInTheDocument();
});

function renderPreview(path = '/') {
    render(
        <MemoryRouter initialEntries={[path]}>
            <Routes>
                <Route path="/start" element={<LibrarySearch />} />
                <Route path="/preview/books" element={<BookPreview />} />
                <Route path="/" element={<BookPreview />} />
                <Route path="/login" element={<h1>登录页面</h1>} />
            </Routes>
        </MemoryRouter>
    );
}

test.each([
    ['关键词搜索', 'C++ & 中文', '/api/books/search', { field: 'name' }],
    ['AI 语义搜索', query, semanticUrl, { top_k: 10 }],
    ['AI 混合检索', '日本推理小说', '/api/books/hybrid-search', { top_k: 5 }],
])('首页%s直接提交给访客列表，保留模式和特殊字符，只查询一次', async (label, q, url, params) => {
    renderPreview('/start');
    fireEvent.click(screen.getByRole('radio', { name: label }));
    const input = screen.getByLabelText('搜索图书');
    fireEvent.change(input, { target: { value: '  ' } });
    fireEvent.submit(screen.getByRole('search'));
    fireEvent.compositionStart(input);
    fireEvent.change(input, { target: { value: '  ' + q + '  ' } });
    fireEvent.submit(screen.getByRole('search'));
    expect(axios.get).not.toHaveBeenCalled();
    fireEvent.compositionEnd(input);
    fireEvent.click(screen.getByRole('button', { name: '搜索' }));
    await screen.findByRole('button', { name: '书架' });
    expect(screen.getByRole('radio', { name: label })).toBeChecked();
    expect(screen.getByLabelText('搜索图书')).toHaveValue(q);
    expect(axios.get).toHaveBeenCalledTimes(1);
    expect(axios.get).toHaveBeenCalledWith(url, expect.objectContaining({ params: { q, ...params } }));
});

test('直接打开访客搜索链接时，不允许通过搜索参数打开问答', async () => {
    renderPreview('/preview/books?mode=qa&q=三体');
    await screen.findByText('未找到相关图书');
    expect(screen.getByRole('radio', { name: '关键词搜索' })).toBeChecked();
    expect(axios.get).toHaveBeenCalledWith('/api/books/search', expect.objectContaining({
        params: { q: '三体', field: 'name' },
    }));
});

async function expectLoginPrompt(action) {
    fireEvent.click(screen.getByRole('button', { name: action }));
    expect(await screen.findByText('收藏或借阅前请先登录！')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '去登录' }));
    expect(await screen.findByText('登录页面')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText('去登录')).not.toBeInTheDocument());
}

test.each([/借\s*阅/, /收\s*藏/])('访客点击搜索后展示图书卡片，%s 仍要求登录', async action => {
    renderPreview();
    await enterQuery();
    fireEvent.click(screen.getByRole('button', { name: '搜索' }));
    expect(await screen.findByAltText(hit.name)).toHaveAttribute('src', expect.stringContaining(hit.isbn));
    await expectLoginPrompt(action);
    expect(axios.post).not.toHaveBeenCalled();
});

async function enterQuestion() {
    await screen.findByText('暂无图书');
    fireEvent.click(screen.getByRole('radio', { name: 'AI 智能问答' }));
    const input = screen.getByLabelText('图书问题');
    fireEvent.change(input, { target: { value: '  推荐科幻小说  ' } });
    return input;
}

test('智能问答提交问题，展示馆藏回答及对应来源，清空后隐藏回答', async () => {
    const answer = '推荐阅读这部描写外星文明的小说 [1]。';
    mockAnswer(answer, false);
    renderReader();
    const input = await enterQuestion();
    fireEvent.keyDown(input, { key: 'Enter', keyCode: 13, shiftKey: true });
    expect(axios.post).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: /发\s*送/ }));
    expect(streamQuestion).toHaveBeenCalledWith({ question: '推荐科幻小说' }, expect.anything(), expect.any(Function));
    const response = within(await screen.findByRole('article'));
    expect(response.getByText('馆藏回答')).toBeInTheDocument();
    expect(response.getByText(answer)).toBeInTheDocument();
    const source = within(response.getByRole('listitem'));
    expect(source.getByText('[1] 三体Ⅱ')).toBeInTheDocument();
    expect(source.getByText(hit.author)).toBeInTheDocument();
    expect(source.getByText('库存 3 本')).toBeInTheDocument();
    expect(source.getByAltText(hit.name)).toHaveAttribute('src', expect.stringContaining(hit.isbn));
    fireEvent.click(screen.getByRole('button', { name: /清\s*空/ }));
    expect(input).toHaveValue('');
    expect(screen.queryByRole('article')).not.toBeInTheDocument();
});

function mockAnswer(answer, fallback) {
    streamQuestion.mockImplementationOnce(async (_, signal, emit) => {
        emit('start', { request_id: 'id', conversation_id: 'chat', max_rounds: 5 });
        emit('delta', { text: answer });
        emit('sources', { books: [hit] });
        emit('done', { request_id: 'id', fallback });
    });
}

test('访客回车提问，模型降级时展示本地书单，借阅来源图书仍需登录', async () => {
    const answer = '以下是相关馆藏。';
    mockAnswer(answer, true);
    renderPreview();
    const input = await enterQuestion();
    fireEvent.keyDown(input, { key: 'Enter', keyCode: 13 });
    expect(await screen.findByText('本地检索结果')).toBeInTheDocument();
    expect(screen.getByText(answer)).toBeInTheDocument();
    expect(screen.getByText('[1] 三体Ⅱ')).toBeInTheDocument();
    await expectLoginPrompt(/借\s*阅/);
    expect(streamQuestion).toHaveBeenCalledTimes(1);
});

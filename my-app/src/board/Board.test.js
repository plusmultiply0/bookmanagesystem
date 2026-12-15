import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { memberApi } from '../api/session';
import BoardPage from '../messageboard';

jest.mock('axios', () => ({ create: () => ({}) }));
jest.mock('../api/session', () => ({ memberApi: { get: jest.fn(), post: jest.fn() } }));

beforeAll(() => {
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
    const original = window.getComputedStyle;
    window.getComputedStyle = element => original(element);
});

beforeEach(() => {
    localStorage.clear();
    localStorage.setItem('loggedUser', '小林');
    memberApi.get.mockReset();
    memberApi.post.mockReset();
});

const first = {
    id: 37, fromId: '一舟', content: '想读《山茶文具店》', settop: 1, likeNum: 3, createTime: '1696000000000',
    child: [{ id: 12, fromId: '小林', content: '我也想读', createTime: '1696100000000' }],
};
const next = { ...first, id: 53, fromId: '小林', content: '希望增加座位', settop: 0, child: [], createTime: '1696200000000' };
const visit = () => render(<MemoryRouter><BoardPage /></MemoryRouter>);
const button = name => screen.getByRole('button', { name });

test('置顶优先，统计区分主留言和回复，读者看不到管理操作', async () => {
    memberApi.get.mockResolvedValue({ data: [next, first] });
    localStorage.setItem('admin', 'false');
    visit();
    const cards = await screen.findAllByRole('article');
    expect(cards[0]).toHaveTextContent(first.content);
    expect(cards[0]).toHaveTextContent('我也想读');
    expect(screen.queryByRole('button', { name: /管理.*的留言|删除/ })).toBeNull();
    const overview = screen.getByRole('complementary');
    expect(overview).toHaveTextContent('全部留言2我的留言1全部回复1');
    fireEvent.click(button('留言须知与概览'));
    expect(button('留言须知与概览')).toHaveAttribute('aria-expanded', 'true');
});

test('加载失败可以重试，空留言不能提交，发送失败保留草稿，成功后重新读取服务器 ID', async () => {
    memberApi.get.mockRejectedValueOnce(new Error()).mockResolvedValueOnce({ data: [] })
        .mockResolvedValue({ data: [next] });
    memberApi.post.mockRejectedValueOnce(new Error()).mockResolvedValue({});
    visit();
    expect(screen.getByRole('status', { name: '正在加载留言' })).toBeInTheDocument();
    fireEvent.click(await screen.findByText('重新加载'));
    fireEvent.click(await screen.findByText('写第一条留言'));
    const draft = screen.getByRole('textbox', { name: '写留言' });
    expect(draft).toHaveFocus();
    expect(button(/发布留言/)).toBeDisabled();
    fireEvent.change(draft, { target: { value: next.content } });
    fireEvent.click(button(/发布留言/));
    await screen.findByText(/已保留内容/);
    expect(draft).toHaveValue(next.content);
    fireEvent.click(button(/发布留言/));
    await screen.findByRole('article');
    expect(draft).toHaveValue('');
    fireEvent.click(button(/回复 0/));
    fireEvent.change(screen.getByRole('textbox', { name: '回复小林' }), { target: { value: '补充' } });
    fireEvent.click(button(/发布回复/));
    await waitFor(() => expect(memberApi.post).toHaveBeenLastCalledWith('/addmbcomment',
        expect.objectContaining({ type: 'child', commentId: 53, content: '补充' })));
    await waitFor(() => expect(screen.queryByText('补充')).toBeNull());
});

test('管理员取消置顶后按时间重排，点赞和删除回复正确更新', async () => {
    localStorage.setItem('admin', 'true');
    memberApi.get.mockResolvedValue({ data: [first, next] });
    memberApi.post.mockResolvedValue({});
    visit();
    const [pinned] = await screen.findAllByRole('article');
    fireEvent.click(button('管理一舟的留言'));
    fireEvent.click(await screen.findByText('取消置顶'));
    await waitFor(() => expect(screen.getAllByRole('article')[0]).toHaveTextContent(next.content));
    expect(memberApi.post).toHaveBeenCalledWith('/settopmbcomment',
        expect.objectContaining({ id: 37, settop: 0, createTime: first.createTime }));
    fireEvent.click(within(pinned).getByRole('button', { name: /点赞/ }));
    await within(pinned).findByText(/已赞 4/);
    fireEvent.click(button('删除小林的回复'));
    const dialog = await screen.findByRole('dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: /删\s*除/ }));
    await waitFor(() => expect(screen.queryByText('我也想读')).toBeNull());
    expect(screen.getByRole('complementary')).toHaveTextContent('全部回复0');
});

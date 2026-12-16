import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import axios from 'axios';
import PersonalCenter from '../self';
import { loanTotals } from './ReadingStats';

jest.mock('axios', () => {
    const client = { get: jest.fn(), post: jest.fn() };
    return { ...client, create: () => client };
});

beforeAll(() => {
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
    const original = window.getComputedStyle;
    window.getComputedStyle = element => original(element);
});

const info = { username: '林知秋', sex: '女', tel: '13800000000', intro: '喜欢散文' };
const button = name => screen.getByRole('button', { name });
const field = (input, value) => fireEvent.change(input, { target: { value } });
const close = () => waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

beforeEach(() => {
    localStorage.clear();
    localStorage.setItem('loggedUser', info.username);
    axios.get.mockReset();
    axios.post.mockReset().mockResolvedValue({ data: { msg: 'ok！' } });
});

function visit(overrides = {}) {
    const sources = {
        '/api/notifications?count=1': { unread: 0 },
        '/selfdata': info,
        '/selfidea': [{ id: 1, text: '不积跬步，无以至千里。' }],
        '/userprofilealldata': [{ type: '历史', value: 1 }, { type: '文学', value: 2 }],
        '/collectdata': [{ isbn: '42' }],
        '/borrowdata': ({ history }) => history ? [{}, {}] : [{ borrownum: 3 }],
        ...overrides,
    };
    axios.get.mockImplementation(async (url, { params }) => {
        const source = sources[url];
        return { data: typeof source === 'function' ? source(params) : source };
    });
    render(<MemoryRouter initialEntries={['/home/self']}><PersonalCenter /></MemoryRouter>);
}

test('按在借册数汇总，临期包含今天和第三天，排除过期与更远日期', () => {
    expect(loanTotals([
        { borrownum: 1, shouldreturndate: '2026-12-29' },
        { borrownum: 2, shouldreturndate: '2026-12-30' },
        { borrownum: 1, shouldreturndate: '2027-01-02' },
        { borrownum: 2, shouldreturndate: '2027-01-03' },
        { borrownum: 0, shouldreturndate: '2026-12-31' },
    ], new Date(2026, 11, 30, 20))).toEqual({ current: 6, due: 3 });
});

test('概览展示账号实际数据和快捷入口，电话默认隐藏，可切换显示', async () => {
    visit();
    await screen.findByText('138****0000');
    expect(screen.queryByText(info.tel)).not.toBeInTheDocument();
    fireEvent.click(button('显示电话号码'));
    expect(screen.getByText(info.tel)).toBeVisible();
    fireEvent.click(button('隐藏电话号码'));
    const stats = within(screen.getByRole('region', { name: '阅读概览' }));
    expect(stats.getByRole('link', { name: /当前在借/ })).toHaveTextContent('3 本');
    expect(stats.getByRole('link', { name: /我的收藏/ })).toHaveTextContent('1 本');
    expect(stats.getByRole('link', { name: /累计借阅/ })).toHaveTextContent('2 次');
    expect(screen.getByText('文学')).toBeVisible();
    expect(screen.getByText('查看个性推荐')).toHaveAttribute('href', '/home/userProfile');
    expect(screen.getByText('借阅历史')).toHaveAttribute('href', '/home/borrowHistory');
});

test('编辑校验电话号码，取消后重置，保存失败保留输入，允许清空简介', async () => {
    visit();
    await screen.findByText('138****0000');
    fireEvent.click(button('编辑资料'));
    field(await screen.findByLabelText('电话号码'), 'bad');
    fireEvent.click(await screen.findByRole('button', { name: '保存修改' }));
    await screen.findByText('请检查电话号码格式');
    expect(axios.post).not.toHaveBeenCalled();
    fireEvent.click(button(/取\s*消/));
    await close();
    fireEvent.click(button('编辑'));
    expect(await screen.findByLabelText('电话号码')).toHaveValue(info.tel);
    field(screen.getByLabelText('个人简介'), '');
    axios.post.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce({ data: { ...info, intro: '' } });
    fireEvent.click(await screen.findByRole('button', { name: '保存修改' }));
    await screen.findByText(/资料保存失败/);
    expect(screen.getByLabelText('个人简介')).toHaveValue('');
    fireEvent.click(await screen.findByRole('button', { name: '保存修改' }));
    await screen.findByText('还没有填写个人简介');
    expect(axios.post).toHaveBeenLastCalledWith('/selfchange', { username: info.username, tel: info.tel, intro: '' });
});

test.each([false, true])('修改密码只提交原密码与新密码，不一致或失败时不显示成功，管理员=%s', async admin => {
    if (admin) localStorage.setItem('admin', 'true');
    visit();
    fireEvent.click(button('账号安全'));
    const password = await screen.findByLabelText('新密码');
    field(screen.getByLabelText('原密码'), 'OldPass9!');
    field(password, 'TestOnly!4321');
    field(screen.getByLabelText('确认密码'), 'different');
    fireEvent.click(await screen.findByRole('button', { name: '确认修改' }));
    await screen.findByText('两次输入的密码不一致');
    expect(axios.post).not.toHaveBeenCalled();
    expect(screen.getByText('密码强度较强')).toBeVisible();
    field(screen.getByLabelText('确认密码'), 'TestOnly!4321');
    axios.post.mockRejectedValueOnce(new Error('offline'));
    fireEvent.click(await screen.findByRole('button', { name: '确认修改' }));
    await screen.findByText(/未能确认修改结果/);
    expect(screen.queryByText('密码已修改')).toBeNull();
    axios.post.mockResolvedValueOnce({ data: { access_token: 'rotated' } });
    fireEvent.click(await screen.findByRole('button', { name: '确认修改' }));
    await screen.findByText('密码已修改');
    expect(axios.post).toHaveBeenLastCalledWith('/pwdchange', {
        currentPassword: 'OldPass9!', password: 'TestOnly!4321',
    });
});

test('座右铭拒绝空白，失败时保留草稿，清空需二次确认且失败不移除', async () => {
    visit();
    fireEvent.click(await screen.findByText('添加座右铭'));
    const input = screen.getByLabelText('座右铭内容');
    field(input, '   ');
    expect(button('保存座右铭')).toBeDisabled();
    field(input, '  学而时习之  ');
    axios.post.mockRejectedValueOnce(new Error('offline'));
    fireEvent.click(button('保存座右铭'));
    await screen.findByText(/添加失败/);
    expect(input).toHaveValue('  学而时习之  ');
    axios.post.mockResolvedValueOnce({ data: { msg: 'ok！', id: 2 } });
    fireEvent.click(button('保存座右铭'));
    await screen.findByText('学而时习之', { selector: 'li' });
    fireEvent.click(button('全部删除'));
    await screen.findByText(/全部 2 条座右铭/);
    fireEvent.keyDown(document, { key: 'Escape', keyCode: 27 });
    await close();
    expect(axios.post).toHaveBeenCalledTimes(2);
    fireEvent.click(button('全部删除'));
    axios.post.mockRejectedValueOnce(new Error('offline'));
    fireEvent.click(await screen.findByRole('button', { name: '确认清空' }));
    await screen.findByText(/清空失败/);
    expect(screen.getByText('学而时习之')).toBeInTheDocument();
    fireEvent.click(await screen.findByRole('button', { name: '确认清空' }));
    await screen.findByText(/写下喜欢的句子/);
    expect(axios.post).toHaveBeenLastCalledWith('/delideas', { username: info.username });
});

test('资料请求失败时其他板块仍然可用，重试只拉取资料', async () => {
    const getInfo = jest.fn().mockImplementationOnce(() => { throw new Error(); }).mockReturnValue(info);
    visit({ '/selfdata': getInfo, '/selfidea': [], '/userprofilealldata': [] });
    await screen.findByText('重新加载个人资料');
    expect(button('编辑资料')).toBeDisabled();
    expect(button('添加座右铭')).toBeEnabled();
    expect(screen.getByText(/借阅或收藏喜欢的图书后/)).toBeVisible();
    fireEvent.click(button('重新加载个人资料'));
    await screen.findByText('138****0000');
    expect(button('编辑资料')).toBeEnabled();
    expect(getInfo).toHaveBeenCalledTimes(2);
    expect(axios.get.mock.calls.filter(([url]) => url === '/collectdata')).toHaveLength(1);
});

test('重复内容的座右铭按编号单删，失败时保留并可重试', async () => {
    visit({ '/selfidea': [{ id: 7, text: '静读' }, { id: 9, text: '静读' }] });
    const actions = await screen.findAllByRole('button', { name: '删除座右铭「静读」' });
    fireEvent.click(actions[0]);
    axios.post.mockRejectedValueOnce(new Error('offline'));
    fireEvent.click(await screen.findByRole('button', { name: '确认删除' }));
    await screen.findByText('删除失败，请重试。');
    fireEvent.click(await screen.findByRole('button', { name: '确认删除' }));
    await screen.findByText('已删除这条座右铭');
    expect(axios.post).toHaveBeenLastCalledWith('/delidea', { id: 9 });
    expect(screen.getAllByText('静读', { selector: 'li' })).toHaveLength(1);
});

test('原密码必填，不能和新密码相同，错误时保留弹窗', async () => {
    visit();
    fireEvent.click(button('账号安全'));
    field(await screen.findByLabelText('新密码'), 'NewTest9!');
    field(screen.getByLabelText('确认密码'), 'NewTest9!');
    fireEvent.click(button('确认修改'));
    await screen.findByText('请输入原密码');
    field(screen.getByLabelText('原密码'), 'NewTest9!');
    fireEvent.click(button('确认修改'));
    await screen.findByText('新密码不能与原密码相同');
    expect(axios.post).not.toHaveBeenCalled();
    field(screen.getByLabelText('原密码'), 'Original7!');
    axios.post.mockRejectedValueOnce({ response: { status: 403 } });
    fireEvent.click(button('确认修改'));
    await screen.findByText('原密码不正确，请重新输入。');
    expect(screen.getByLabelText('新密码')).toHaveValue('NewTest9!');
});

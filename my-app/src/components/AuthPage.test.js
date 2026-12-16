import '@testing-library/jest-dom';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import axios from 'axios';
import AuthPage from './AuthPage';

jest.mock('axios', () => ({ create: () => ({}), post: jest.fn() }));
jest.mock('./puzzle/LoginChallenge', () => ({ identity, onVerified }) => identity && (
    <button type="button" onClick={() => onVerified('single-use')}>完成测试拼图</button>
));

beforeAll(() => {
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
    const getStyle = window.getComputedStyle;
    window.getComputedStyle = element => getStyle(element);
});

beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    axios.post.mockReset();
});

afterEach(() => jest.useRealTimers());

function openPage(path = '/login') {
    return render(
        <MemoryRouter initialEntries={[path]}>
            <Routes>
                <Route path="/login" element={<AuthPage />} />
                <Route path="/register" element={<AuthPage register />} />
                <Route path="/home/bookList" element={<h1>进入馆藏</h1>} />
                <Route path="/home/admin" element={<h1>管理中心</h1>} />
            </Routes>
        </MemoryRouter>
    );
}

const fill = (placeholder, value) => fireEvent.change(screen.getByPlaceholderText(placeholder), { target: { value } });
const verify = async () => fireEvent.click(await screen.findByText('完成测试拼图'));
const login = () => fireEvent.click(screen.getByRole('button', { name: /登\s*录/ }));
async function submit() {
    await waitFor(() => expect(screen.getByRole('button', { name: /登\s*录/ })).not.toHaveClass('ant-btn-loading'));
    login();
    await verify();
}

function enterLogin() {
    fill('请输入用户名', '读者甲');
    fill('请输入密码', 'demo');
}

test('从权限页进入时可预选管理员身份，不自动登录', () => {
    openPage({ pathname: '/login', state: { adminLogin: true } });
    expect(screen.getByRole('radio', { name: '管理员登录' })).toBeChecked();
    expect(axios.post).not.toHaveBeenCalled();
    expect(localStorage.getItem('admin')).toBeNull();
});

test.each([false, true])('拼图通过后携带正确身份，清理访客会话并进入对应首页，管理员 %s', async isAdmin => {
    axios.post.mockResolvedValue({ data: { access_token: 'test-token' } });
    sessionStorage.setItem('bookQA.guest', 'guest');
    sessionStorage.setItem('bookQA.conversation', 'previous');
    localStorage.setItem('admin', 'true');
    openPage();
    if (isAdmin) fireEvent.click(screen.getByText('管理员登录'));
    enterLogin();
    login();
    expect(await screen.findByText('完成测试拼图')).toBeInTheDocument();
    expect(axios.post).not.toHaveBeenCalled();
    await verify();
    await screen.findByText(isAdmin ? '管理中心' : '进入馆藏');
    expect(axios.post).toHaveBeenCalledWith(expect.stringMatching(/\/login$/),
        { username: '读者甲', password: 'demo', isAdmin, captchaToken: 'single-use' }, expect.anything());
    expect(localStorage.getItem('loggedToken')).toBe('test-token');
    expect(localStorage.getItem('loggedUser')).toBe('读者甲');
    expect(localStorage.getItem('admin')).toBe(isAdmin ? 'true' : null);
    expect(sessionStorage.getItem('bookQA.guest')).toBeNull();
    expect(sessionStorage.getItem('bookQA.conversation')).toBeNull();
});

test('服务故障不算密码错误，两次身份验证失败后仍能成功登录', async () => {
    axios.post.mockRejectedValueOnce(new Error('network'))
        .mockRejectedValueOnce({ response: { status: 401, data: { remaining: 2 } } })
        .mockRejectedValueOnce({ response: { status: 401, data: { remaining: 1 } } })
        .mockResolvedValueOnce({ data: { access_token: 'ok' } });
    openPage();
    enterLogin();
    await submit();
    await screen.findByText(/登录服务暂时不可用/);
    await submit();
    await screen.findByText(/还可尝试 2 次/);
    await submit();
    await screen.findByText(/还可尝试 1 次/);
    await submit();
    await screen.findByText('进入馆藏');
    expect(localStorage.getItem('lockoutTime')).toBeNull();
});

test('第三次认证错误后锁定 30 秒，重开页面按原截止时间解锁', async () => {
    jest.useFakeTimers();
    axios.post.mockRejectedValueOnce({ response: { status: 401, data: { remaining: 2 } } })
        .mockRejectedValueOnce({ response: { status: 401, data: { remaining: 1 } } })
        .mockRejectedValueOnce({ response: { status: 429, data: { kind: 'credentials', retryAfter: 30 } } });
    const view = openPage();
    enterLogin();
    for (const text of [/还可尝试 2 次/, /还可尝试 1 次/, /连续 3 次登录失败/]) {
        await submit();
        await screen.findByText(text);
    }
    expect(axios.post).toHaveBeenCalledTimes(3);
    const until = Number(localStorage.getItem('lockoutTime'));
    expect(until - Date.now()).toBeGreaterThan(29000);
    view.unmount();
    jest.setSystemTime(until - 2000);
    openPage();
    expect(screen.getByText(/请在 2 秒后重试/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /登\s*录/ })).toBeDisabled();
    act(() => { jest.advanceTimersByTime(2000); });
    expect(screen.getByRole('button', { name: /登\s*录/ })).toBeEnabled();
    expect(localStorage.getItem('lockoutTime')).toBeNull();
});

test('切换到注册页会取消在途登录请求', async () => {
    axios.post.mockReturnValue(new Promise(() => {}));
    openPage();
    enterLogin();
    await submit();
    await waitFor(() => expect(axios.post).toHaveBeenCalledTimes(1));
    const { signal } = axios.post.mock.calls[0][2];
    fireEvent.click(screen.getByText('立即注册'));
    expect(signal.aborted).toBe(true);
});

test('注册校验会阻止不匹配的密码和未同意的条款，打开条款不会自动同意', async () => {
    openPage('/register');
    fill('建议组合字母、数字和符号', 'Sample-123456');
    expect(screen.getByText('密码强度较强')).toBeInTheDocument();
    fill('再次输入密码', 'other');
    fireEvent.click(screen.getByText('创建账号'));
    await screen.findByText('两次输入的密码不一致');
    await screen.findByText('请阅读并同意读者服务条款');
    fireEvent.click(screen.getByText('《读者服务条款》'));
    expect(await screen.findByRole('dialog')).toHaveTextContent('读者账号');
    fireEvent.click(screen.getByText('我已阅读'));
    expect(screen.getByRole('checkbox')).not.toBeChecked();
    expect(axios.post).not.toHaveBeenCalled();
});

test('重名时保留表单，成功后只带用户名进入读者登录', async () => {
    axios.post.mockRejectedValueOnce({ response: { status: 401 } })
        .mockResolvedValueOnce({ data: { ok: 'true' } });
    openPage('/register');
    fill('设置登录用户名', '读者甲');
    fill('建议组合字母、数字和符号', 'demo');
    fill('再次输入密码', 'demo');
    fill('请输入电话号码', '12345678901');
    fireEvent.mouseDown(screen.getByRole('combobox'));
    fireEvent.click(screen.getByText('其他'));
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(screen.getByText('创建账号'));
    await screen.findByText(/该用户名已被使用/);
    fill('设置登录用户名', ' 读者乙 ');
    fireEvent.click(screen.getByText('创建账号'));
    await screen.findByText('注册成功');
    expect(axios.post).toHaveBeenLastCalledWith(expect.stringMatching(/\/register$/),
        { nickname: '读者乙', password: 'demo', phone: '12345678901', gender: '其他' }, expect.anything());
    fireEvent.click(screen.getByText('前往登录'));
    expect(screen.getByPlaceholderText('请输入用户名')).toHaveValue('读者乙');
    expect(screen.getByPlaceholderText('请输入密码')).toHaveValue('');
    expect(screen.getByRole('radio', { name: '读者登录' })).toBeChecked();
});

test.each(['/login', '/register'])('%s 手机上的装饰图和桌面插画共享同一个完整地址', path => {
    const { container } = openPage(path);
    const desktop = container.querySelector('.auth-landscape img');
    const mobile = container.querySelector('.library-auth').style.getPropertyValue('--auth-picture');
    expect(mobile).toBe(`url("${desktop.src}")`);
});

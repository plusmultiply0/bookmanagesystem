import '@testing-library/jest-dom';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import axios from 'axios';
import LibraryRoutes from '../LibraryRoutes';
import { localDate } from './loanDates';

jest.mock('axios', () => {
    const client = { get: jest.fn(), post: jest.fn() };
    return { ...client, create: () => client };
});

beforeEach(() => sessionStorage.clear());

beforeAll(() => {
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
    const style = window.getComputedStyle;
    window.getComputedStyle = element => style(element);
});

const book = { name: '春山', author: '林秋', isbn: '123', type: '文学', number: 3 };
const row = { id: 7, name: book.name, book, borrowdate: '2025-02-01', shouldreturndate: localDate(new Date()),
    borrownum: 2, returnnum: 1, ischecking: 1 };
const fee = { ...row, number: 2, borrowtimestamp: Date.now() - 34 * 86400000, ispayfine: 0, isreturnbook: 0 };
const click = name => fireEvent.click(screen.getByRole('button', { name }));
const auth = { headers: { Authorization: 'Bearer test-token' } };

function visit(path, current = [], history = [], fees = []) {
    localStorage.clear();
    localStorage.setItem('loggedUser', '读者甲');
    localStorage.setItem('loggedToken', 'test-token');
    axios.post.mockReset();
    axios.get.mockReset().mockImplementation(async (url, options) => {
        if (url === '/api/notifications?count=1') return { data: { unread: 0 } };
        return { data: url === '/defaultdata' ? fees : options.params.history ? history : current };
    });
    render(<MemoryRouter initialEntries={['/home/' + path]}><LibraryRoutes /></MemoryRouter>);
}

test('多册借阅分别计数，取消不提交，申请成功只更新目标行', async () => {
    visit('borrowList', [row], [], [fee]);
    await screen.findByText('今日到期', {}, { timeout: 12000 });
    expect(screen.getByLabelText('借阅概览')).toHaveTextContent('当前在借2册3 天内到期2册归还待审核1册已逾期0册');
    click('再还 1 册');
    const modal = within(await screen.findByRole('dialog'));
    expect(modal.getByText(/查看费用明细/)).toHaveAttribute('href', '/home/defaultRecord');
    fireEvent.click(modal.getByRole('button', { name: /取\s*消/ }));
    expect(axios.post).not.toHaveBeenCalled();
    axios.post.mockResolvedValueOnce({ data: { borrownum: 1, returnnum: 2 } });
    click('再还 1 册');
    click('确认申请');
    await screen.findByText('待审核 2 册');
    expect(axios.post).toHaveBeenCalledWith('/beforetoreturn', {
        id: 7, name: book.name, borrowusr: '读者甲', expectedCount: 2, expectedPending: 1,
    }, auth);
    expect(screen.getByText('在借 1 册')).toBeVisible();
});

test('仅待审核的图书不能重复提交，被拒绝后可以重新申请', async () => {
    visit('borrowList', [{ ...row, borrownum: 0 }, { ...row, id: 8, ischecking: -1, returnnum: 0 }]);
    await screen.findByText('审核未通过');
    click(/归还待审核/);
    expect(screen.getAllByRole('article')).toHaveLength(1);
    click('查看申请');
    expect(await screen.findByText(/申请已提交/)).toBeVisible();
    expect(screen.queryByRole('button', { name: '确认申请' })).toBeNull();
    expect(axios.post).not.toHaveBeenCalled();
});

test('历史分组并排除未知日期的时长，三页标签沿用原路径', async () => {
    visit('borrowHistory', [], [{ ...row, returndate: '2025-02-06' },
        { ...row, id: 8, borrowdate: '', returndate: '2025-04-12' }, { ...row, id: 9, returndate: '' }]);
    expect(await screen.findByText('2025 年 2 月')).toBeVisible();
    expect(screen.getByText('日期未记录')).toBeVisible();
    expect(screen.getByLabelText('历史概览')).toHaveTextContent('平均借阅时长5天');
    expect(screen.getByText('借阅 5 天')).toBeVisible();
    fireEvent.click(within(screen.getByRole('navigation', { name: '借阅管理' })).getByText('图书违约'));
    expect(await screen.findByText('暂无图书违约记录')).toBeVisible();
});

test('模拟缴费不收集卡号密码，成功后仅变更一笔同名记录', async () => {
    visit('defaultRecord', [], [], [fee, { ...fee, id: 8 }]);
    await screen.findByText('12.00');
    axios.post.mockResolvedValueOnce({ data: { ispayfine: 1 } });
    fireEvent.click(screen.getAllByRole('button', { name: '模拟缴费' })[0]);
    const modal = within(await screen.findByRole('dialog'));
    expect(modal.queryByRole('textbox')).toBeNull();
    expect(modal.getByText(/不会实际扣款/)).toBeVisible();
    fireEvent.click(modal.getByRole('button', { name: '确认模拟缴费' }));
    await waitFor(() => expect(screen.getByLabelText('违约概览')).toHaveTextContent('待缴罚金6.00元'));
    expect(axios.post).toHaveBeenCalledWith('/defaultpay', { id: 7, name: book.name, username: '读者甲' }, auth);
    expect(screen.getAllByRole('button', { name: '模拟缴费' })).toHaveLength(1);
});

test('请求失败允许重试，不把失败或无效账单当作无违约', async () => {
    visit('defaultRecord', [], [], [{ ...fee, borrowtimestamp: null }]);
    expect(await screen.findByText('暂时无法确认违约情况')).toBeVisible();
    expect(screen.queryByText('暂无图书违约记录')).toBeNull();
    axios.get.mockRejectedValueOnce(new Error('offline'));
    fireEvent.click(within(screen.getByRole('navigation', { name: '借阅管理' })).getByText('借阅历史'));
    await screen.findByText('暂时无法加载借阅历史');
    click(/重新加载/);
    expect(await screen.findByText('还没有借阅记录')).toBeVisible();
});

test('批量申请每种一册，跳过全部待审，逐笔显示冲突并重新核对', async () => {
    visit('borrowList', [row, { ...row, id: 9, name: '深海' }, { ...row, id: 10, borrownum: 0 }]);
    await screen.findByText('批量归还');
    click('批量归还');
    fireEvent.click(screen.getByLabelText('全选可还书目'));
    click('申请归还 2 册');
    expect(axios.post).not.toHaveBeenCalled();
    axios.post.mockResolvedValueOnce({ data: { borrownum: 1, returnnum: 2 } })
        .mockRejectedValueOnce({ response: { status: 409, data: { msg: '申请已变化' } } });
    click('确认批量申请');
    expect(await screen.findByText('申请已变化')).toBeVisible();
    expect(screen.getByText('已提交 1 / 2 册')).toBeVisible();
    expect(axios.post.mock.calls.map(call => call[1].id)).toEqual([7, 9]);
    const done = await screen.findByRole('button', { name: /完\s*成/ });
    await waitFor(() => expect(done).not.toHaveClass('ant-btn-loading'));
    fireEvent.click(done);
    await waitFor(() => expect(axios.get.mock.calls.filter(([url]) => url === '/borrowdata')).toHaveLength(2));
    expect(axios.get.mock.calls.filter(([url]) => url === '/defaultdata')).toHaveLength(1);
});

test('日历选中应还日，切换页面后恢复筛选，重置回全部书目', async () => {
    visit('borrowList', [row, { ...row, id: 8, shouldreturndate: '' }]);
    fireEvent.click(await screen.findByText(/应还日历/));
    click(row.shouldreturndate + ' 应还 2 册');
    expect(screen.getAllByRole('article')).toHaveLength(1);
    const tab = title => fireEvent.click(within(screen.getByRole('navigation', { name: '借阅管理' })).getByText(title));
    tab('借阅历史');
    await screen.findByText('还没有借阅记录');
    tab('我的借阅');
    await screen.findByText('今日到期');
    expect(screen.getAllByRole('article')).toHaveLength(1);
    click(/重置/);
    expect(screen.getAllByRole('article')).toHaveLength(2);
});

test('从历史定位书目时绕过已有筛选，多条同名借阅按借出日匹配', async () => {
    sessionStorage.setItem('loans.v2.current.读者甲', JSON.stringify({ keyword: '深海' }));
    await act(async () => {
        visit('borrowHistory', [row, { ...row, id: 8, borrowdate: '2024-01-01' }], [row]);
    });
    fireEvent.click(await screen.findByText('查看在借'));
    expect(await screen.findByText('退出定位')).toBeVisible();
    expect(screen.getAllByRole('article')).toHaveLength(1);
    expect(sessionStorage.getItem('loans.v2.current.读者甲')).toContain('深海');
    click('退出定位');
    expect(screen.getAllByRole('article')).toHaveLength(2);
});

test('账单先定位本次借阅，切换到已缴时不带出同名旧账单', async () => {
    const late = { ...row, shouldreturndate: '2025-03-01' };
    await act(async () => {
        visit('borrowList', [late], [], [fee, { ...fee, id: 9, borrowdate: '2024-01-01', ispayfine: 1 }]);
    });
    fireEvent.click(await screen.findByText('查看违约'));
    expect(await screen.findByText('退出定位')).toBeVisible();
    expect(screen.getAllByRole('article')).toHaveLength(1);
    fireEvent.change(screen.getByLabelText('违约状态'), { target: { value: 'paid' } });
    expect(screen.getByText('没有符合筛选条件的记录')).toBeVisible();
    expect(screen.queryByRole('article')).toBeNull();
});

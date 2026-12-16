import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { memberApi } from '../api/session';
import AdminCenter from './AdminCenter';

jest.mock('../api/session', () => ({ memberApi: { get: jest.fn(), post: jest.fn() } }));
jest.mock('../utils/logout', () => jest.fn());

const index = { matched: 840, missing: 0, stale: 0, extra: 0 };
const record = { id: 3, action: '编辑图书', group: '馆藏', result: 'success', target: '围城', operator: '馆员',
    time: '2026-12-10T20:00:00', changes: [{ field: '可借库存', before: '2', after: '8' }] };
const tasks = { enabled: true, state: 'idle', latest: 1, items: [], page: 1, pages: 1, total: 0 };

beforeAll(() => {
    window.scrollTo = jest.fn();
    const style = window.getComputedStyle;
    window.getComputedStyle = node => style(node);
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
});
beforeEach(() => {
    localStorage.setItem('loggedUser', '馆员');
    localStorage.setItem('admin', 'true');
    memberApi.get.mockReset().mockImplementation(async url => {
        if (url.includes('operation-logs?id=')) return { data: record };
        if (url.includes('operation-logs')) return { data: { ...tasks, total: 1, items: [record], groups: ['馆藏', '库存'] } };
        if (url.includes('index-status')) return { data: { books: 840, total: 840, healthy: true, vector: index, bm25: index } };
        return { data: tasks };
    });
    memberApi.post.mockReset().mockResolvedValue({ data: { msg: '已提交' } });
});

function open(page) {
    render(<MemoryRouter><AdminCenter page={page} /></MemoryRouter>);
}

test('操作记录支持四组筛选且可逐字段对比', async () => {
    open('logs');
    await screen.findByText('查看详情');
    await screen.findByRole('option', { name: '馆藏' });
    expect(screen.queryByLabelText('数据来源')).toBeNull();
    fireEvent.change(screen.getByLabelText('操作人'), { target: { value: 'editor' } });
    fireEvent.change(screen.getByLabelText('开始日期'), { target: { value: '2026-12-10' } });
    fireEvent.change(screen.getByLabelText('结束日期'), { target: { value: '2026-12-11' } });
    fireEvent.change(screen.getByLabelText('业务类型'), { target: { value: '馆藏' } });
    fireEvent.change(screen.getByLabelText('操作结果'), { target: { value: 'success' } });
    fireEvent.click(screen.getByText('查询'));
    await waitFor(() => expect(memberApi.get).toHaveBeenCalledTimes(2));
    const params = new URL(memberApi.get.mock.calls[1][0], 'http://localhost').searchParams;
    expect(Object.fromEntries(params)).toMatchObject({
        operator: 'editor', group: '馆藏', result: 'success', start: '2026-12-10', end: '2026-12-11',
    });
    fireEvent.click(await screen.findByText('查看详情'));
    expect(await screen.findByText('修改前')).toBeVisible();
    expect(screen.getByText('8')).toBeVisible();
});

test('必须填写确认文字才能全量重建', async () => {
    open('indexes');
    await screen.findByText('已开启');
    expect(await screen.findAllByText('100%')).toHaveLength(2);
    fireEvent.click(screen.getByText('全量重建'));
    expect(await screen.findByRole('button', { name: '确认重建' })).toBeDisabled();
    expect(memberApi.post).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText(/请输入/), { target: { value: '全量重建' } });
    fireEvent.click(screen.getByText('确认重建'));
    expect(memberApi.post).toHaveBeenCalledWith('/api/admin/index-tasks',
        { source: 'live', mode: 'rebuild', confirmation: '全量重建' });
});

test('运行中禁止重复触发维护', async () => {
    memberApi.get.mockImplementation(async url => ({ data: url.includes('index-status') ?
        { books: 840, total: 840, healthy: true, vector: index, bm25: index } : { ...tasks, state: 'running' } }));
    open('indexes');
    await screen.findByText('执行中');
    expect(screen.getByText('全量重建')).toBeDisabled();
    expect(screen.getByText('检查索引')).toBeDisabled();
    expect(screen.getByText('增量同步')).toBeDisabled();
});

test('普通读者不能加载维护记录', () => {
    localStorage.setItem('admin', 'false');
    open('indexes');
    expect(screen.getByText('需要管理员权限')).toBeVisible();
    expect(memberApi.get).not.toHaveBeenCalled();
});

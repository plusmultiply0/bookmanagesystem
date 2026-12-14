import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { deleteAllChats, deleteChat, listChats, renameChat } from '../api/chat';
import ChatHistory from './ChatHistory';

jest.mock('../api/chat', () => ({
    listChats: jest.fn(), deleteAllChats: jest.fn(), deleteChat: jest.fn(), renameChat: jest.fn(),
}));

beforeAll(() => {
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
    const computed = window.getComputedStyle;
    window.getComputedStyle = el => computed(el);
});

afterEach(() => jest.resetAllMocks());

test('按日期分组，翻页不覆盖已有对话，点击切换和新建', async () => {
    const select = jest.fn();
    const create = jest.fn();
    listChats.mockResolvedValueOnce({
        items: [{ conversation_id: 'c', title: '科幻小说', updated_at: new Date().toISOString() }],
        has_more: true,
    }).mockResolvedValueOnce({
        items: [{ conversation_id: 'd', title: '旧书', updated_at: '2020-01-01T00:00:00Z' }],
        has_more: false,
    });
    render(<ChatHistory selected="c" onSelect={select} onNew={create} />);
    expect(await screen.findByText('科幻小说')).toHaveAttribute('aria-current', 'true');
    expect(screen.getByText('今天')).toBeInTheDocument();
    fireEvent.click(screen.getByText('加载更多对话'));
    fireEvent.click(await screen.findByText('旧书'));
    expect(select).toHaveBeenCalledWith('d');
    expect(screen.getByText('科幻小说')).toBeInTheDocument();
    expect(screen.getByText('更早')).toBeInTheDocument();
    fireEvent.click(screen.getAllByText('新对话')[0]);
    expect(create).toHaveBeenCalledTimes(1);
});

const item = { conversation_id: 'c', title: '馆藏', updated_at: '2020-01-01T00:00:00Z' };

test('重命名同步当前标题与版本，空标题不可提交', async () => {
    const renamed = jest.fn();
    const updated = { ...item, title: '新书单', version: 3 };
    listChats.mockResolvedValueOnce({ items: [item] }).mockResolvedValue({ items: [updated] });
    renameChat.mockResolvedValue(updated);
    render(<ChatHistory selected="c" onRename={renamed} />);
    fireEvent.click(await screen.findByLabelText('管理对话 馆藏'));
    fireEvent.click(await screen.findByText('重命名'));
    const input = await screen.findByLabelText('对话标题');
    fireEvent.change(input, { target: { value: '   ' } });
    expect(screen.getByRole('button', { name: '保存标题' })).toBeDisabled();
    fireEvent.change(input, { target: { value: ' 新书单 ' } });
    fireEvent.click(screen.getByRole('button', { name: '保存标题' }));
    expect(await screen.findByText('新书单')).toBeVisible();
    expect(renamed).toHaveBeenCalledWith(updated);
    expect(renameChat).toHaveBeenCalledWith('c', '新书单', expect.anything());
});

test.each([false, true])('删除历史需要确认并在成功后重置当前对话 clearAll=%s', async all => {
    const reset = jest.fn();
    listChats.mockResolvedValueOnce({ items: [item] }).mockResolvedValue({ items: [] });
    render(<ChatHistory selected="c" onNew={reset} />);
    if (all) fireEvent.click(await screen.findByText('清空全部历史'));
    else {
        fireEvent.click(await screen.findByLabelText('管理对话 馆藏'));
        fireEvent.click(await screen.findByText('删除对话'));
    }
    const dialog = within(await screen.findByRole('dialog'));
    const action = all ? deleteAllChats : deleteChat;
    expect(action).not.toHaveBeenCalled();
    fireEvent.click(dialog.getByText('确认删除'));
    await waitFor(() => expect(reset).toHaveBeenCalledTimes(1));
    expect(action).toHaveBeenCalledTimes(1);
    expect(screen.queryByText('馆藏')).toBeNull();
});

import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/react';
import { listChats } from '../api/chat';
import ChatHistory from './ChatHistory';

jest.mock('../api/chat', () => ({ listChats: jest.fn() }));

beforeAll(() => {
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {} });
});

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

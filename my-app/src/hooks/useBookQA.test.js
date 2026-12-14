import { act, renderHook, waitFor } from '@testing-library/react';
import { streamQuestion, currentChat, loadChat, saveChat, deleteChat } from '../api/chat';
import useBookQA from './useBookQA';

jest.mock('../api/chat', () => ({
    streamQuestion: jest.fn(), currentChat: jest.fn(), loadChat: jest.fn(),
    saveChat: jest.fn(), deleteChat: jest.fn(),
}));

afterEach(() => { jest.resetAllMocks(); });

function answer(_, signal, emit) {
    emit('start', { conversation_id: 'chat', request_id: 'r', guest_token: 'guest', max_rounds: 5 });
    emit('delta', { text: '推荐' });
    emit('delta', { text: '《三体Ⅱ》' });
    emit('sources', { books: [{ key: 16 }] });
    emit('done', { request_id: 'r', fallback: true });
}

test('忽略空白，去除两端空白并阻止重复请求，完成后才保存会话', async () => {
    const { result } = renderHook(useBookQA);
    act(() => result.current.setQuestion('  '));
    await act(async () => { await result.current.submit(); });
    expect(streamQuestion).not.toHaveBeenCalled();
    streamQuestion.mockImplementation(answer);
    act(() => result.current.setQuestion('  推荐科幻小说  '));
    await act(async () => {
        const first = result.current.submit();
        result.current.submit();
        await first;
    });
    expect(streamQuestion).toHaveBeenCalledTimes(1);
    expect(result.current.turns[0]).toMatchObject({
        question: '推荐科幻小说', answer: '推荐《三体Ⅱ》', sources: [{ key: 16 }], fallback: true,
    });
    expect(saveChat).toHaveBeenCalledWith('chat', 'guest');
    expect(result.current.loading).toBe(false);
});

function pendingQuestion() {
    const { result, unmount } = renderHook(useBookQA);
    let resolve;
    streamQuestion.mockReturnValue(new Promise(done => { resolve = done; }));
    act(() => result.current.setQuestion('科幻小说'));
    act(() => { result.current.submit(); });
    const [, signal, emit] = streamQuestion.mock.calls[0];
    act(() => emit('delta', { text: '部分' }));
    expect(result.current.loading).toBe(true);
    expect(result.current.draft.answer).toBe('部分');
    return { result, unmount, signal, resolve, emit };
}

test.each(['clear', 'stop', 'unmount'])('%s 取消进行中的请求并忽略迟到的回答', async mode => {
    const { result, signal, resolve, emit, unmount } = pendingQuestion();
    act(() => { if (mode === 'unmount') unmount(); else result.current[mode](); });
    expect(signal.aborted).toBe(true);
    await act(async () => { answer(null, signal, emit); resolve(); });
    expect(result.current.turns).toEqual([]);
    if (mode === 'clear') expect(result.current.draft).toBeNull();
});

test('其他标签切换账户会停止生成并清除本页的内容与临时凭证', () => {
    const { result, signal } = pendingQuestion();
    act(() => window.dispatchEvent(new StorageEvent('storage', { key: 'loggedToken' })));
    expect(signal.aborted).toBe(true);
    expect(saveChat).toHaveBeenCalledWith(null);
    expect(result.current.draft).toBeNull();
});

test.each([429, 503])('收到 %i 后可按原问题重试并展示本地书单', async status => {
    const { result } = renderHook(useBookQA);
    streamQuestion.mockRejectedValueOnce({ status }).mockImplementationOnce(answer);
    act(() => result.current.setQuestion('推荐科幻小说'));
    await act(async () => { await result.current.submit(); });
    expect(result.current.error).toBeTruthy();
    expect(result.current.loading).toBe(false);
    await act(async () => { await result.current.retry(); });
    expect(streamQuestion.mock.calls[1][0]).toEqual({ question: '推荐科幻小说' });
    expect(result.current.error).toBeFalsy();
    expect(result.current.turns[0].fallback).toBe(true);
});

test('刷新恢复、重新生成失败保留旧答案，重试成功后替换，清空删除远端历史', async () => {
    currentChat.mockReturnValue('chat');
    const old = { question: '第一本', request_id: 'old', answer: '原回答' };
    loadChat.mockResolvedValue([old]);
    deleteChat.mockResolvedValue({});
    const { result } = renderHook(useBookQA);
    await waitFor(() => expect(result.current.turns).toEqual([old]));
    streamQuestion.mockRejectedValueOnce({ status: 503 }).mockImplementationOnce(answer);
    await act(async () => { await result.current.regenerate(); });
    expect(result.current.turns).toEqual([old]);
    await act(async () => { await result.current.retry(); });
    expect(streamQuestion.mock.calls[1][0]).toEqual({
        question: '第一本', conversation_id: 'chat', regenerate_id: 'old',
    });
    expect(result.current.turns).toHaveLength(1);
    expect(result.current.turns[0].request_id).toBe('r');
    act(() => result.current.clear());
    expect(deleteChat).toHaveBeenCalledWith('chat');
});

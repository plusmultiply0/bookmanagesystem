import { act, renderHook } from '@testing-library/react';
import { askBooks } from '../api/books';
import useBookQA from './useBookQA';

jest.mock('../api/books', () => ({ askBooks: jest.fn() }));

const answer = { answer: '推荐《三体Ⅱ》', sources: [{ key: 16 }], fallback: false };

afterEach(() => { jest.resetAllMocks(); });

test('忽略空白问题，提交时去除两端空白并阻止重复请求', async () => {
    const { result } = renderHook(useBookQA);
    act(() => result.current.setQuestion('  '));
    await act(async () => { await result.current.submit(); });
    expect(askBooks).not.toHaveBeenCalled();

    askBooks.mockResolvedValue({ data: answer });
    act(() => result.current.setQuestion('  推荐科幻小说  '));
    await act(async () => {
        const first = result.current.submit();
        result.current.submit();
        await first;
    });
    expect(askBooks).toHaveBeenCalledTimes(1);
    expect(askBooks).toHaveBeenCalledWith('推荐科幻小说', expect.anything());
    expect(result.current.result).toEqual(answer);
    expect(result.current.loading).toBe(false);
});

function pendingQuestion() {
    const { result, unmount } = renderHook(useBookQA);
    let resolve;
    askBooks.mockReturnValue(new Promise(done => { resolve = done; }));
    act(() => result.current.setQuestion('科幻小说'));
    act(() => { result.current.submit(); });
    const signal = askBooks.mock.calls[0][1];
    expect(result.current.loading).toBe(true);
    return { result, unmount, signal, resolve };
}

test('清空时取消进行中的请求并忽略迟到的回答', async () => {
    const { result, signal, resolve } = pendingQuestion();
    act(() => result.current.clear());
    expect(signal.aborted).toBe(true);
    await act(async () => { resolve({ data: answer }); });
    expect(result.current.question).toBe('');
    expect(result.current.loading).toBe(false);
    expect(result.current.result).toBeNull();
});

test('卸载时取消进行中的请求', () => {
    const { signal, unmount } = pendingQuestion();
    unmount();
    expect(signal.aborted).toBe(true);
});

test.each([429, 503])('收到 %i 后可按原问题重试并展示本地书单', async status => {
    const { result } = renderHook(useBookQA);
    const local = { ...answer, fallback: true };
    askBooks.mockRejectedValueOnce({ response: { status } }).mockResolvedValueOnce({ data: local });
    act(() => result.current.setQuestion('推荐科幻小说'));
    await act(async () => { await result.current.submit(); });
    expect(result.current.error).toBeTruthy();
    expect(result.current.loading).toBe(false);
    await act(async () => { await result.current.submit(); });
    expect(askBooks).toHaveBeenNthCalledWith(2, '推荐科幻小说', expect.anything());
    expect(result.current.error).toBeFalsy();
    expect(result.current.result).toEqual(local);
});

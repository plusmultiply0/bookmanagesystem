import { act, renderHook, waitFor } from '@testing-library/react';
import { getBooks, searchBooks, semanticSearchBooks, hybridSearchBooks } from '../api/books';
import useBookSearch from './useBookSearch';

jest.mock('../api/books', () => ({
    getBooks: jest.fn(),
    searchBooks: jest.fn(),
    semanticSearchBooks: jest.fn(),
    hybridSearchBooks: jest.fn(),
}));

const catalog = [{ key: 1 }, { key: 2 }];
const ranked = [{ key: 2, score: 0.8 }, { key: 1, score: 0.6 }];
const input = value => ({ target: { value } });

async function setup(mode = 'keyword') {
    getBooks.mockResolvedValue({ data: catalog });
    const { result } = renderHook(useBookSearch);
    await waitFor(() => expect(result.current.books).toEqual(catalog));
    if (mode !== 'keyword') act(() => result.current.handleModeChange(mode));
    return result;
}

afterEach(() => {
    jest.useRealTimers();
    jest.resetAllMocks();
});

test('关键词模式等待中文输入结束，并仅在最后一次修改 300ms 后搜索', async () => {
    const result = await setup();
    expect(result.current.mode).toBe('keyword');
    jest.useFakeTimers();
    searchBooks.mockResolvedValue({ data: [catalog[0]] });
    act(() => result.current.handleCompositionStart());
    act(() => result.current.handleChange(input('san')));
    act(() => result.current.handleSearch('san'));
    act(() => { jest.advanceTimersByTime(500); });
    expect(searchBooks).not.toHaveBeenCalled();

    act(() => result.current.handleCompositionEnd(input('三')));
    act(() => { jest.advanceTimersByTime(200); });
    act(() => result.current.handleChange(input('三体')));
    act(() => { jest.advanceTimersByTime(299); });
    expect(searchBooks).not.toHaveBeenCalled();
    await act(async () => { jest.advanceTimersByTime(1); });
    expect(searchBooks).toHaveBeenCalledTimes(1);
    expect(searchBooks).toHaveBeenCalledWith('三体', 'name', expect.anything());
    expect(result.current.books).toEqual([catalog[0]]);
});

test('混合检索只在确认后请求，清空时丢弃迟到的排名', async () => {
    const result = await setup('hybrid');
    let finish;
    hybridSearchBooks.mockReturnValue(new Promise(resolve => { finish = resolve; }));
    act(() => result.current.handleChange(input('推理')));
    expect(result.current.awaitingSubmit).toBe(true);
    expect(hybridSearchBooks).not.toHaveBeenCalled();
    act(() => result.current.handleSearch('推理'));
    const signal = hybridSearchBooks.mock.calls[0][1];
    act(() => result.current.handleChange(input('')));
    expect(signal.aborted).toBe(true);
    await act(async () => { finish({ data: ranked }); });
    expect(result.current.books).toEqual(catalog);
});

test('语义模式仅在主动提交后检索，保留相似度顺序并重置分页', async () => {
    const result = await setup('semantic');
    jest.useFakeTimers();
    semanticSearchBooks.mockResolvedValue({ data: ranked });
    act(() => result.current.handlePageChange(2));
    act(() => result.current.handleChange(input(' 外星文明 ')));
    act(() => { jest.advanceTimersByTime(1000); });
    expect(result.current.awaitingSubmit).toBe(true);
    expect(semanticSearchBooks).not.toHaveBeenCalled();
    expect(searchBooks).not.toHaveBeenCalled();
    await act(async () => { result.current.handleSearch(' 外星文明 '); });
    expect(semanticSearchBooks).toHaveBeenCalledTimes(1);
    expect(semanticSearchBooks).toHaveBeenCalledWith('外星文明', expect.anything());
    expect(result.current.awaitingSubmit).toBe(false);
    expect(result.current.books).toEqual(ranked);
    expect(result.current.current).toBe(1);
});

test.each(['清空输入', '切换模式'])('%s时取消在途语义请求，忽略迟到的结果', async action => {
    const result = await setup('semantic');
    let resolveSearch;
    semanticSearchBooks.mockReturnValue(new Promise(resolve => { resolveSearch = resolve; }));
    act(() => result.current.handleChange(input('推理小说')));
    act(() => result.current.handleSearch('推理小说'));
    const signal = semanticSearchBooks.mock.calls[0][1];
    expect(result.current.loading).toBe(true);
    if (action === '切换模式') {
        act(() => result.current.handleModeChange('keyword'));
    } else {
        act(() => {
            result.current.handleSearch('');
            result.current.handleChange(input(''));
        });
    }
    expect(signal.aborted).toBe(true);
    await act(async () => { resolveSearch({ data: ranked }); });
    expect(result.current.keyword).toBe('');
    expect(result.current.loading).toBe(false);
    expect(result.current.books).toEqual(catalog);
    expect(getBooks).toHaveBeenCalledTimes(1);
});

test('语义服务异常后按原搜索内容重试', async () => {
    const result = await setup('semantic');
    semanticSearchBooks.mockRejectedValueOnce({ response: { status: 503 } })
        .mockResolvedValueOnce({ data: ranked });
    act(() => result.current.handleChange(input('历史')));
    await act(async () => { result.current.handleSearch('历史'); });
    expect(result.current.error).toBeTruthy();
    await act(async () => { result.current.retry(); });
    expect(semanticSearchBooks).toHaveBeenNthCalledWith(2, '历史', expect.anything());
    expect(result.current.error).toBeFalsy();
    expect(result.current.books).toEqual(ranked);
});

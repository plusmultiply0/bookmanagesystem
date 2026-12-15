import { renderHook } from '@testing-library/react';
import { useReadingActivity } from './ReadingActivity';

const originalFetch = global.fetch;
const cryptoDescriptor = Object.getOwnPropertyDescriptor(window, 'crypto');
const events = () => global.fetch.mock.calls.map(([, args]) => JSON.parse(args.body));

beforeEach(() => {
    localStorage.setItem('loggedUser', 'test-reader');
    localStorage.setItem('loggedToken', 'test-token');
    Object.defineProperty(window, 'crypto', { configurable: true, value: require('crypto').webcrypto });
    global.fetch = jest.fn().mockResolvedValue({});
});

afterEach(() => {
    localStorage.clear();
    global.fetch = originalFetch;
    if (cryptoDescriptor) Object.defineProperty(window, 'crypto', cryptoDescriptor);
    else delete window.crypto;
});

test('完成搜索后只上报当前页，翻页沿用会话，用户和关键词不进请求体', () => {
    const request = { keyword: '私人检索' };
    const { rerender, result } = renderHook(({ key, ready }) =>
        useReadingActivity('test-reader', ready && request, 'hybrid', [{ key }]),
        { initialProps: { key: 1, ready: false } });
    expect(events()).toHaveLength(0);
    rerender({ key: 2, ready: true });
    rerender({ key: 2, ready: true });
    result.current(2);
    rerender({ key: 3, ready: true });
    const rows = events();
    expect(rows.map(r => r.action)).toEqual(['search', 'impression', 'view', 'impression']);
    expect(rows.map(r => r.book_ids)).toEqual([[], [2], [2], [3]]);
    expect(new Set(rows.map(r => r.session_id)).size).toBe(1);
    expect(new Set(rows.map(r => r.event_id)).size).toBe(4);
    expect(JSON.stringify(rows)).not.toMatch(/私人检索|test-reader|test-token/);
});

test('跳过访客、管理员和已切换的账号', () => {
    const { result } = renderHook(() => useReadingActivity(null, {}, 'catalog', [{ key: 2 }]));
    result.current(2);
    localStorage.setItem('admin', 'true');
    renderHook(() => useReadingActivity('test-reader', {}, 'recommend', [{ key: 1 }]));
    localStorage.removeItem('admin');
    renderHook(() => useReadingActivity('other-reader', {}, 'catalog', [{ key: 1 }]));
    expect(events()).toHaveLength(0);
});

test('空结果只记搜索，网络异常不影响页面', () => {
    global.fetch.mockRejectedValue(new Error('offline'));
    renderHook(() => useReadingActivity('test-reader', {}, 'semantic', []));
    expect(events().map(r => r.action)).toEqual(['search']);
});

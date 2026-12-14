import { askBooks } from './books';
import { currentChat, deleteChat, loadChat, saveChat, streamQuestion } from './chat';

jest.mock('./books', () => ({ askBooks: jest.fn(), baseURL: 'http://localhost' }));

beforeEach(() => { global.fetch = jest.fn(); });
afterEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    delete global.fetch;
    jest.resetAllMocks();
});

test('仅明确关闭多轮时使用单轮接口，其他错误不重放', async () => {
    const emit = jest.fn();
    const payload = { question: '找书' };
    fetch.mockResolvedValueOnce({ ok: false, status: 503, json: async () => ({ detail: 'chat_disabled' }) });
    askBooks.mockResolvedValueOnce({ data: { answer: '书目' } });
    await streamQuestion(payload, undefined, emit);
    expect(emit).toHaveBeenCalledWith('single', { answer: '书目' });
    fetch.mockResolvedValueOnce({ ok: false, status: 503, json: async () => ({}) });
    await expect(streamQuestion(payload, undefined, emit)).rejects.toMatchObject({ status: 503 });
    expect(askBooks).toHaveBeenCalledTimes(1);
});

test('访客凭证放在请求头，登录后不混用两种身份', async () => {
    saveChat('test-id', 'guest-credential');
    fetch.mockResolvedValue({ ok: true, json: async () => ({ turns: [] }) });
    await loadChat(currentChat());
    expect(fetch.mock.calls[0][0]).not.toContain('guest-credential');
    expect(fetch.mock.calls[0][1].headers).toEqual({ 'X-Guest-Token': 'guest-credential' });
    localStorage.setItem('loggedToken', 'access-token');
    await deleteChat(currentChat());
    expect(fetch.mock.calls[1][1].headers).toEqual({ Authorization: 'Bearer access-token' });
    saveChat(null);
    expect(sessionStorage.length).toBe(0);
});

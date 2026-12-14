import { askBooks, baseURL } from './books';
import { readEvents } from '../utils/sseParser';

const sessionKey = 'bookQA.conversation';
const guestKey = 'bookQA.guest';

export const currentChat = () => sessionStorage.getItem(sessionKey);
export function saveChat(id, guest) {
    if (id) sessionStorage.setItem(sessionKey, id);
    else sessionStorage.removeItem(sessionKey);
    if (guest) sessionStorage.setItem(guestKey, guest);
    if (!id) sessionStorage.removeItem(guestKey);
}

async function request(path, method, signal, payload) {
    const token = localStorage.getItem('loggedToken');
    const guest = sessionStorage.getItem(guestKey);
    const headers = {};
    if (token) headers.Authorization = 'Bearer ' + token;
    else if (guest) headers['X-Guest-Token'] = guest;
    if (payload) headers['Content-Type'] = 'application/json';
    const response = await fetch(baseURL + '/api/books/' + path, {
        method, signal, headers, body: JSON.stringify(payload), cache: 'no-store',
    });
    if (!response.ok) {
        const { detail } = await response.json().catch(() => ({}));
        throw Object.assign(new Error(), { status: response.status, detail });
    }
    return response;
}

export async function loadChat(id, signal) {
    const response = await request('conversations/' + encodeURIComponent(id), 'GET', signal);
    return (await response.json()).turns;
}

export function deleteChat(id) {
    return request('conversations/' + encodeURIComponent(id), 'DELETE');
}

export async function streamQuestion(payload, signal, emit) {
    try {
        const response = await request('ask/stream', 'POST', signal, payload);
        await readEvents(response.body, emit);
    } catch (error) {
        // 仅在服务器明确关闭多轮时使用单轮请求，不重放已开始计费的流。
        if (error.status !== 503 || error.detail !== 'chat_disabled') throw error;
        const { data } = await askBooks(payload.question, signal);
        emit('single', data);
    }
}

import axios from 'axios';
import { baseURL } from './books';

const api = axios.create({ baseURL, timeout: 10000 });

export function getLoans(username, signal) {
    return api.get('/borrowdata', { params: { username, history: false }, signal });
}

export function getHistory(username, signal) {
    return api.get('/borrowdata', { params: { username, history: true }, signal });
}

export function getProfile(username, signal) {
    return api.get('/selfdata', { params: { username }, signal });
}

export function updateProfile(username, { tel, intro }) {
    return api.post('/selfchange', { username, tel: tel.trim(), intro: intro.trim() });
}

export function updatePassword(username, password, admin) {
    return api.post('/pwdchange', { username, password, isadmin: admin ? 'true' : null });
}

export function clearMottos(username) {
    return api.post('/delideas', { username });
}

export function getMottos(username, signal) {
    return api.get('/selfidea', { params: { username }, signal });
}

export function addMotto(username, text) {
    return api.post('/addidea', { username, text });
}

export function getInterests(username, signal) {
    return api.get('/userprofile', { params: { username }, signal });
}

export async function getCategories(username, signal) {
    const { data } = await api.get('/userprofilealldata', { params: { username }, signal });
    if (!Array.isArray(data)) throw new Error('类别数据格式错误');
    // 接口按集合返回类别，同次数的类别也要有稳定的次序。
    const counts = new Map();
    for (const row of data) {
        const type = typeof row?.type === 'string' ? row.type.trim() : '';
        const value = Number(row?.value);
        if (type && Number.isSafeInteger(value) && value > 0) {
            counts.set(type, (counts.get(type) || 0) + value);
        }
    }
    const categories = Array.from(counts, ([type, value]) => ({ type, value }));
    categories.sort((a, b) => b.value - a.value || a.type.localeCompare(b.type, 'zh-CN'));
    return { data: categories };
}

export function getRecommendations(tags, signal) {
    return api.post('/userrecommend', { tagarray: tags }, { signal });
}

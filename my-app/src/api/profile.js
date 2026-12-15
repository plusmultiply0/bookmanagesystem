import { memberApi as api } from './session';

export function getLoans(username, signal) {
    return api.get('/borrowdata', { params: { username, history: false }, signal });
}

export function getHistory(username, signal) {
    return api.get('/borrowdata', { params: { username, history: true }, signal });
}

export function getProfile(username, signal) {
    return api.get('/selfdata', { params: { username }, signal });
}

export function updateAvatar(image) {
    if (!image) return api.post('/selfavatar', { reset: true });
    const form = new FormData();
    form.append('avatar', image, 'avatar.jpg');
    return api.post('/selfavatar', form);
}

export function updateProfile(username, { tel, intro }) {
    return api.post('/selfchange', { username, tel: tel.trim(), intro: intro.trim() });
}

export async function updatePassword(currentPassword, password) {
    const token = localStorage.getItem('loggedToken');
    const { data } = await api.post('/pwdchange', { currentPassword, password });
    if (!data?.access_token || localStorage.getItem('loggedToken') !== token) throw new Error();
    localStorage.setItem('loggedToken', data.access_token);
}

export function deleteMotto(id) {
    return api.post('/delidea', { id });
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

export function topInterests(categories) {
    return categories?.slice(0, 3).map(item => item.type);
}

export async function getInterests(username, signal) {
    const { data } = await getCategories(username, signal);
    return { data: topInterests(data) };
}

export async function getCategories(username, signal) {
    const { data } = await api.get('/userprofilealldata', { params: { username }, signal });
    if (!Array.isArray(data)) throw new Error('类别数据格式错误');
    // 接口按集合返回类别，同次数的类别也要有稳定的次序。
    const counts = new Map();
    for (const row of data) {
        // 图表与标签沿用类别原文。
        const type = typeof row?.type === 'string' && row.type.trim() ? row.type : '';
        const value = Number(row?.value);
        if (type && Number.isSafeInteger(value) && value > 0) {
            counts.set(type, (counts.get(type) || 0) + value);
        }
    }
    const categories = Array.from(counts, ([type, value]) => ({ type, value }));
    categories.sort((a, b) => b.value - a.value || a.type.localeCompare(b.type, 'zh-CN'));
    return { data: categories };
}

export function getRecommendations(batch, signal, ai = false) {
    const options = { params: { limit: 6, batch }, signal };
    return ai
        ? api.post('/api/recommendations/rerank', null, { ...options, timeout: 30000 })
        : api.get('/api/recommendations', options);
}

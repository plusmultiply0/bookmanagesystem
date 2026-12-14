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

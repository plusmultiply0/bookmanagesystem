import axios from 'axios';
import { baseURL } from './books';

const api = axios.create({ baseURL, timeout: 10000 });

export function getLoans(username, signal) {
    return api.get('/borrowdata', { params: { username, history: false }, signal });
}

export function getHistory(username, signal) {
    return api.get('/borrowdata', { params: { username, history: true }, signal });
}

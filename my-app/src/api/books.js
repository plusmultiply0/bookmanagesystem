import axios from 'axios';

import { baseURL } from './base';
import { memberApi } from './session';

export { baseURL };
const api = axios.create({
    baseURL,
    timeout: 10000,
});

export function getBooks(signal) {
    return api.get('/bookdata', { signal });
}

export function getPopularBooks(signal) {
    return api.get('/hotborrowdata', { signal });
}

export function getCollectedBooks(signal) {
    return api.get('/hotcollectdata', { signal });
}

export function getNewBooks(signal) {
    return api.get('/newbookrecommenddata', { signal });
}

export function searchBooks(q, field, signal) {
    return api.get('/api/books/search', { params: { q, field }, signal });
}

export function semanticSearchBooks(q, signal) {
    // 首次请求需要加载本地模型，普通搜索仍使用默认超时。
    return api.get('/api/books/semantic-search', {
        params: { q, top_k: 10 },
        signal,
        timeout: 60000,
    });
}

export function hybridSearchBooks(q, signal) {
    return api.get('/api/books/hybrid-search', {
        params: { q, top_k: 5 }, signal, timeout: 60000,
    });
}

export function askBooks(question, signal) {
    return api.post('/api/books/ask', { question }, { signal, timeout: 95000 });
}

export function getReaderCollections(username, signal) {
    return memberApi.get('/collectdata', { params: { username }, signal });
}

export function getReaderLoans(username, signal) {
    return memberApi.get('/defaultdata', { params: { username }, signal });
}

export function setCollection(username, isbn, isCollect) {
    return memberApi.post('/tocollect', { username, isbn, isCollect });
}

export function removeCollections(username, isbns) {
    return memberApi.post('/tocollect', { username, isbns, isCollect: true });
}

export function restoreCollections(username, undoToken) {
    return memberApi.post('/tocollect', { username, undoToken });
}

export function borrowBook(loan) {
    return memberApi.post('/toborrow', loan);
}

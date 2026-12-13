import axios from 'axios';

const api = axios.create({
    baseURL: 'http://127.0.0.1:5000',
    timeout: 10000,
});

export function getBooks(signal) {
    return api.get('/bookdata', { signal });
}

export function searchBooks(q, field, signal) {
    return api.get('/api/books/search', { params: { q, field }, signal });
}

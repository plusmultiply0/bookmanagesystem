import { activeBook } from '../loans/active';
export const fields = {
    all: '综合', name: '书名', author: '作者', isbn: 'ISBN', type: '分类', publish: '出版社',
};

const cleanISBN = value => value.replace(/[\s-]/g, '');

export function searchShelf(books, field, keyword) {
    if (!keyword) return books;
    const keys = field === 'all' ? ['name', 'author', 'isbn', 'type', 'publish'] : [field];
    const isbn = cleanISBN(keyword);
    return books.filter(book => keys.some(key => {
        const value = String(book[key] ?? '').toLowerCase();
        return key === 'isbn' ? isbn && cleanISBN(value).includes(isbn) : value.includes(keyword);
    }));
}

export function filterShelf(books, status, category, borrowed) {
    return books.filter(book => {
        if (category && book.type?.trim() !== category) return false;
        if (status === 'available') return book.number > 0;
        if (status === 'empty') return book.number != null && book.number <= 0;
        if (status === 'borrowed') return activeBook(borrowed, book);
        return true;
    });
}

export const orders = { recent: '最近收藏', earliest: '最早收藏', title: '书名排序', stock: '库存优先' };
const collator = new Intl.Collator('zh-CN', { numeric: true });

export function sortShelf(books, order) {
    return [...books].sort((a, b) => {
        if (order === 'title') return collator.compare(a.name ?? '', b.name ?? '');
        if (order === 'stock') return (b.number ?? -1) - (a.number ?? -1);
        if (!a.savedOn || !b.savedOn) return Number(Boolean(b.savedOn)) - Number(Boolean(a.savedOn));
        const diff = a.savedOn.localeCompare(b.savedOn);
        return order === 'earliest' ? diff : -diff;
    });
}

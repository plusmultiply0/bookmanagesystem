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
        if (status === 'borrowed') return borrowed?.has(book.name);
        return true;
    });
}

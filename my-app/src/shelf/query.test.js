import { filterShelf, searchShelf, sortShelf } from './query';

const a = { name: '江南小记', type: '文学', publish: '秋山书社', isbn: '978-123-X', number: 0, savedOn: '2026-04-01' };
const b = { name: '月色', author: '江南', isbn: '456', number: 3, savedOn: null };
const c = { name: '春', author: null, isbn: null, number: null, savedOn: '2026-06-01' };
const books = [a, b, c];

test('综合搜索覆盖五个字段，单字段搜索不混入同名作者，兼容 ISBN 空格和连字符', () => {
    expect(searchShelf(books, 'all', '江南')).toEqual([a, b]);
    expect(searchShelf(books, 'name', '江南')).toEqual([a]);
    expect(searchShelf(books, 'all', '山书')).toEqual([a]);
    expect(searchShelf(books, 'all', '文学')).toEqual([a]);
    expect(searchShelf(books, 'isbn', '978 123x')).toEqual([a]);
    expect(searchShelf(books, 'isbn', '-')).toEqual([]);
    expect(searchShelf(books, 'author', 'null')).toEqual([]);
});

test('分类、库存和在借状态可与搜索组合，库存未知不算借完', () => {
    const loans = new Map([['江南小记', {}]]);
    expect(filterShelf(books, 'empty', '', loans)).toEqual([a]);
    expect(filterShelf(books, 'available', '', loans)).toEqual([b]);
    expect(filterShelf(books, 'available', '文学', loans)).toEqual([]);
    expect(filterShelf(searchShelf(books, 'all', '江南'), 'borrowed', '文学', loans)).toEqual([a]);
});

test('新旧收藏排序均将日期未知放在末尾，库存排序区分未知与零，不修改数据源', () => {
    expect(sortShelf(books, 'recent')).toEqual([c, a, b]);
    expect(sortShelf(books, 'earliest')).toEqual([a, c, b]);
    expect(sortShelf(books, 'stock')).toEqual([b, a, c]);
    expect(sortShelf(books, 'title')).toEqual([c, a, b]);
    expect(books).toEqual([a, b, c]);
});

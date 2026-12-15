import { utils, writeFile } from 'xlsx';

export function exportShelf(books, filename) {
    const rows = books.map(book => ({
        '图书编号': book.id ?? book.key,
        '图书名称': book.name,
        '图书作者': book.author,
        '出版社': book.publish,
        '图书类别': book.type,
        '出版日期': book.pubdate,
        ISBN: String(book.isbn ?? ''),
        '价格': book.price == null ? '' : book.price + '元',
        '可借数量': book.number ?? '未知',
        '收藏日期': book.savedOn || '日期未知',
        '内容简介': book.intro,
    }));
    const sheet = utils.json_to_sheet(rows);
    sheet['!cols'] = [12, 32, 24, 28, 14, 16, 20, 12, 12, 16, 60].map(wch => ({ wch }));
    const workbook = utils.book_new();
    utils.book_append_sheet(workbook, sheet, '我的收藏');
    writeFile(workbook, filename, { compression: true });
}

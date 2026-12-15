// 老服务未提供图书编号时保留书名匹配。已标记无法关联的借阅不套用到同名版本。
export function activeLoans(records) {
    const result = new Map();
    for (const row of records || []) {
        if (Number(row.isreturnbook) !== 0) continue;
        const id = row.book_id ?? row.book?.key;
        if (id == null && ('book_id' in row || row.book === null)) continue;
        const key = id == null ? row.name : Number(id);
        const prev = result.get(key);
        const first = prev && prev.shouldreturndate < row.shouldreturndate ? prev : row;
        result.set(key, { ...first, number: Number(prev?.number || 0) + Number(row.number || 1) });
    }
    return result;
}

export function activeBook(loans, book) {
    return loans?.get(Number(book.key ?? book.id)) ?? loans?.get(book.name);
}

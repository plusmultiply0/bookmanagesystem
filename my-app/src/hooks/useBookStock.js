import { createContext, useContext, useMemo } from 'react';

// 同一页面的列表、检索缓存与问答来源可能引用不同批次的书目。
export const StockContext = createContext(null);

export default function useBookStock(books) {
    const stock = useContext(StockContext);
    return useMemo(() => {
        if (!stock?.size || !books) return books;
        return books.map(book => stock.has(book.key)
            ? { ...book, number: stock.get(book.key) } : book);
    }, [stock, books]);
}

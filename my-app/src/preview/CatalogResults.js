import Filters, { defaults, filterBooks } from './Filters';
import { useMemo, useRef, useState } from 'react';
import { Pagination } from 'antd';
import ResultState from './ResultState';
import { AppstoreOutlined, UnorderedListOutlined } from '@ant-design/icons';
import BookItem from './BookItem';
import useBookStock from '../hooks/useBookStock';

import { ReadingActivity, useReadingActivity } from '../recommend/ReadingActivity';

export default function CatalogResults({ search, username, renderActions, personal }) {
    const books = useBookStock(search.books);
    const { current: requestedPage, pageSize, loading, error, keyword, awaitingSubmit, handlePageChange, retry } = search;
    const list = useRef(null);
    const [cards, setCards] = useState(() => localStorage.getItem('catalog.view') !== 'list');
    function changeView(grid) {
        setCards(grid);
        localStorage.setItem('catalog.view', grid ? 'grid' : 'list');
    }
    const [filters, setFilters] = useState(defaults);
    const results = useMemo(() => filterBooks(books, filters, personal), [books, filters, personal]);
    function changeFilters(value) {
        setFilters(value);
        handlePageChange(1);
    }
    const current = Math.min(requestedPage, Math.max(1, Math.ceil(results.length / pageSize)));
    const start = (current - 1) * pageSize;
    const page = results.slice(start, start + pageSize);
    const trackView = useReadingActivity(username, search.completed,
        keyword.trim() ? search.mode : 'catalog', page);
    function changePage(next, size) {
        handlePageChange(next, size);
        list.current?.scrollIntoView?.({ block: 'start' });
    }

    function content() {
        if (loading) {
            const ai = search.mode !== 'keyword' && keyword.trim();
            return <ResultState loading message={ai ? '正在检索，首次加载模型可能需要一些时间' : '正在加载馆藏…'} />;
        }
        if (error) return <ResultState message={error} retry={retry} />;
        if (awaitingSubmit) return <ResultState message="按回车或点击搜索，查找相关图书" />;
        if (!books.length) return <ResultState message={keyword.trim() ? '未找到相关图书' : '暂无图书'} />;
        if (!results.length) {
            return <ResultState message="没有符合筛选条件的图书" clear={() => changeFilters(defaults)} />;
        }
        return (
            <>
                <div className={cards ? 'catalog-grid' : 'catalog-rows'}>
                    {page.map(book => <BookItem key={book.key} book={book} compact={!cards}
                        term={search.mode === 'keyword' ? keyword.trim() : ''}
                        actions={renderActions(book)} />)}
                </div>
                <Pagination className="catalog-pagination" current={current} pageSize={pageSize}
                    total={results.length} onChange={changePage} hideOnSinglePage={pageSize === 10} />
            </>
        );
    }
    return (
        <div ref={list}>
            <Filters filters={filters} personal={personal} onChange={changeFilters} count={awaitingSubmit ? 0 : results.length}
                books={awaitingSubmit ? [] : books} ranked={search.mode !== 'keyword' && Boolean(keyword.trim())}>
                <div className="catalog-views" role="group" aria-label="展示方式">
                    <button aria-pressed={cards} onClick={() => changeView(true)}>
                        <AppstoreOutlined aria-hidden="true" />书架
                    </button>
                    <button aria-pressed={!cards} onClick={() => changeView(false)}>
                        <UnorderedListOutlined aria-hidden="true" />列表
                    </button>
                </div>
            </Filters>
            <ReadingActivity.Provider value={trackView}>{content()}</ReadingActivity.Provider>
        </div>
    );
}

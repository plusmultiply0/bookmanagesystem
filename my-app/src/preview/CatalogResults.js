import Filters, { defaults, filterBooks } from './Filters';
import { useState } from 'react';
import { Alert, Button, Pagination, Spin } from 'antd';
import { AppstoreOutlined, UnorderedListOutlined } from '@ant-design/icons';
import BookItem from './BookItem';

export default function CatalogResults({ search, renderActions }) {
    const { books, current, pageSize, loading, error, keyword, awaitingSubmit, handlePageChange, retry } = search;
    const [cards, setCards] = useState(() => localStorage.getItem('catalog.view') !== 'list');
    function changeView(grid) {
        setCards(grid);
        localStorage.setItem('catalog.view', grid ? 'grid' : 'list');
    }
    const [filters, setFilters] = useState(defaults);
    const results = filterBooks(books, filters);
    function changeFilters(value) {
        setFilters(value);
        handlePageChange(1);
    }
    const start = (current - 1) * pageSize;
    const page = results.slice(start, start + pageSize);
    return (
        <>
            <Filters filters={filters} onChange={changeFilters} count={results.length}
                books={books} ranked={search.mode !== 'keyword' && Boolean(keyword.trim())}>
                <div className="catalog-views" role="group" aria-label="展示方式">
                    <button aria-pressed={cards} onClick={() => changeView(true)}>
                        <AppstoreOutlined aria-hidden="true" />书架
                    </button>
                    <button aria-pressed={!cards} onClick={() => changeView(false)}>
                        <UnorderedListOutlined aria-hidden="true" />列表
                    </button>
                </div>
            </Filters>
            {loading ? <Spin /> : error ? <Alert message={error} action={<Button onClick={retry}>重试</Button>} />
                : awaitingSubmit ? <p>按回车或点击搜索，查找相关图书</p>
                : !books.length ? <p>{keyword.trim() ? '未找到相关图书' : '暂无图书'}</p>
                : !results.length ? <p>没有符合筛选条件的图书 <button onClick={() => changeFilters(defaults)}>重置筛选</button></p>
                : <>
                    <div className={cards ? 'catalog-grid' : 'catalog-rows'}>
                        {page.map(book => <BookItem key={book.key} book={book} compact={!cards}
                            term={search.mode === 'keyword' ? keyword.trim() : ''}
                            actions={renderActions(book)} />)}
                    </div>
                    <Pagination className="catalog-pagination" current={current} pageSize={pageSize} total={results.length} onChange={handlePageChange} />
                </>}
        </>
    );
}

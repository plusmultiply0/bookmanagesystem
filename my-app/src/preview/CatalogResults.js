import Filters, { defaults, filterBooks } from './Filters';
import { useState } from 'react';
import { Alert, Button, Card, List, Pagination, Spin, Switch } from 'antd';
import BookItem from './BookItem';

export default function CatalogResults({ search, renderActions }) {
    const { books, current, pageSize, loading, error, keyword, awaitingSubmit, handlePageChange, retry } = search;
    const [cards, setCards] = useState(true);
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
                <Switch aria-label="图片版" checked={cards} checkedChildren="书架" unCheckedChildren="列表"
                    onChange={setCards} />
            </Filters>
            {loading ? <Spin /> : error ? <Alert message={error} action={<Button onClick={retry}>重试</Button>} />
                : awaitingSubmit ? <p>按回车或点击搜索，查找相关图书</p>
                : !books.length ? <p>{keyword.trim() ? '未找到相关图书' : '暂无图书'}</p>
                : !results.length ? <p>没有符合筛选条件的图书 <button onClick={() => changeFilters(defaults)}>重置筛选</button></p>
                : <>
                    {cards ? <div className="catalog-grid">
                        {page.map(book => <BookItem key={book.key} book={book}
                            term={search.mode === 'keyword' ? keyword.trim() : ''}
                            actions={renderActions(book)} />)}
                    </div> : <List dataSource={page} renderItem={book => <List.Item>
                        <Card actions={renderActions(book)}>
                            <Card.Meta title={book.name} description={book.author} />
                        </Card>
                    </List.Item>} />}
                    <Pagination className="catalog-pagination" current={current} pageSize={pageSize} total={results.length} onChange={handlePageChange} />
                </>}
        </>
    );
}

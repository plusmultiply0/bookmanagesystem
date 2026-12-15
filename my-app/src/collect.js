import { useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import useBookStock from './hooks/useBookStock';
import useShelfPreferences from './shelf/useShelfPreferences';
import ShelfHeader from './shelf/ShelfHeader';
import ShelfFilters from './shelf/ShelfFilters';
import { filterShelf, searchShelf, sortShelf } from './shelf/query';
import ShelfStats from './shelf/ShelfStats';
import ShelfToolbar from './shelf/ShelfToolbar';
import ShelfState from './shelf/ShelfState';
import ShelfResults from './shelf/ShelfResults';
import './shelf/Responsive.css';

export default function CollectList() {
    const { collections, personal, renderActions, username } = useOutletContext();
    const { grid, setGrid, order, setOrder } = useShelfPreferences(username);
    const [managing, setManaging] = useState(false);
    const [query, setQuery] = useState('');
    const [field, setField] = useState('all');
    const [category, setCategory] = useState('');
    const [status, setStatus] = useState('all');
    const books = useBookStock(collections.items);
    const keyword = query.trim().toLowerCase();
    const filtered = Boolean(keyword || category || status !== 'all');
    const categories = new Set(books?.map(book => book.type?.trim()).filter(Boolean));
    if (category) categories.add(category);
    const found = searchShelf(books || [], field, keyword);
    const matches = sortShelf(filterShelf(found, status, category, personal.borrowed), order);

    async function removeSelected(ids) {
        if (await collections.remove(ids)) setManaging(false);
    }

    function clear() {
        setQuery('');
        setCategory('');
        setStatus('all');
    }

    return (
        <>
            <ShelfHeader />
            <div className="library-width shelf">
                <ShelfStats books={books} />
                {Boolean(books?.length) && (
                    <>
                        <ShelfToolbar managing={managing} setManaging={setManaging}
                            field={field} setField={setField} query={query} setQuery={setQuery}
                            grid={grid} setGrid={setGrid} books={matches} filtered={filtered} clear={clear} />
                        <ShelfFilters order={order} setOrder={setOrder} status={status} setStatus={setStatus}
                            category={category} setCategory={setCategory}
                            categories={[...categories].sort((a, b) => a.localeCompare(b, 'zh-CN'))}
                            loanReady={Boolean(personal.borrowed)} />
                    </>
                )}
                {matches.length ? (
                    <ShelfResults key={JSON.stringify([field, keyword, category, status])}
                        managing={managing} onRemove={removeSelected}
                        grid={grid} books={matches} term={query.trim()}
                        borrowed={personal.borrowed} actions={renderActions} />
                ) : (
                    <ShelfState books={books} failed={collections.failed} retry={collections.retry}
                        clear={clear} />
                )}
            </div>
        </>
    );
}

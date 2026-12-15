import { useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import useBookStock from './hooks/useBookStock';
import ShelfHeader from './shelf/ShelfHeader';
import { searchShelf } from './shelf/query';
import ShelfStats from './shelf/ShelfStats';
import ShelfToolbar from './shelf/ShelfToolbar';
import ShelfState from './shelf/ShelfState';
import ShelfResults from './shelf/ShelfResults';
import './shelf/Responsive.css';

export default function CollectList() {
    const [grid, setGrid] = useState(true);
    const [query, setQuery] = useState('');
    const [field, setField] = useState('all');
    const { collections, personal, renderActions } = useOutletContext();
    const books = useBookStock(collections.items);
    const keyword = query.trim().toLowerCase();
    const matches = searchShelf(books || [], field, keyword);

    return (
        <>
            <ShelfHeader />
            <div className="library-width shelf">
                <ShelfStats books={books} />
                {Boolean(books?.length) && (
                    <ShelfToolbar field={field} setField={setField} query={query} setQuery={setQuery}
                        grid={grid} setGrid={setGrid} books={matches} />
                )}
                {matches.length ? (
                    <ShelfResults key={JSON.stringify([field, keyword])} grid={grid} books={matches} term={query.trim()}
                        borrowed={personal.borrowed} actions={renderActions} />
                ) : (
                    <ShelfState books={books} failed={collections.failed} retry={collections.retry}
                        clear={() => setQuery('')} />
                )}
            </div>
        </>
    );
}

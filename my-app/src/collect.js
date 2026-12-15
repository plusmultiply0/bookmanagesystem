import { useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import useBookStock from './hooks/useBookStock';
import ShelfHeader from './shelf/ShelfHeader';
import ShelfStats from './shelf/ShelfStats';
import ShelfToolbar from './shelf/ShelfToolbar';
import ShelfResults from './shelf/ShelfResults';

export default function CollectList() {
    const [grid, setGrid] = useState(true);
    const [query, setQuery] = useState('');
    const [field, setField] = useState('name');
    const { collections, personal, renderActions } = useOutletContext();
    const books = useBookStock(collections.items);
    const keyword = query.trim().toLowerCase();
    const matches = (books || []).filter(book => String(book[field] ?? '').toLowerCase().includes(keyword));

    return (
        <>
            <ShelfHeader />
            <div className="library-width shelf">
                <ShelfStats books={books} />
                <ShelfToolbar field={field} setField={setField} query={query} setQuery={setQuery}
                    grid={grid} setGrid={setGrid} books={matches} />
                <ShelfResults key={JSON.stringify([field, keyword])} grid={grid} books={matches}
                    borrowed={personal.borrowed} actions={renderActions} />
            </div>
        </>
    );
}

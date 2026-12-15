import PreviewHero from './PreviewHero';
import { useSearchParams } from 'react-router-dom';
import useBookSearch from '../hooks/useBookSearch';
import CatalogSearch from './CatalogSearch';
import CatalogResults from './CatalogResults';
import BookQA from '../components/BookQA';
import { BookCover } from './BookItem';
import './GuestQA.css';

export default function Catalog({ renderActions, username, personal }) {
    const [params] = useSearchParams();
    const keyword = (params.get('q') || '').trim();
    const requested = params.get('mode');
    const mode = ['semantic', 'hybrid'].includes(requested) ? requested : 'keyword';
    return <SearchPage key={params.toString()} initialSearch={{ keyword, mode }}
        username={username} personal={personal} renderActions={renderActions} />;
}

function SearchPage({ initialSearch, renderActions, username, personal }) {
    const search = useBookSearch(initialSearch);
    return (
        <>
            <PreviewHero>
                <CatalogSearch search={search} username={username} />
            </PreviewHero>
            <div className="library-width preview-content">
                {search.mode === 'qa'
                    ? <BookQA cover={BookCover} renderActions={renderActions} />
                    : <CatalogResults key={JSON.stringify([search.mode, search.field, search.keyword])}
                        search={search} username={username} personal={personal} renderActions={renderActions} />}
            </div>
        </>
    );
}

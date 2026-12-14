import PreviewHero from './preview/PreviewHero';
import { useSearchParams } from 'react-router-dom';
import { previewActions } from './preview/GuestActions';
import useBookSearch from './hooks/useBookSearch';
import CatalogSearch from './preview/CatalogSearch';
import CatalogResults from './preview/CatalogResults';
import BookQA from './components/BookQA';
import { BookCover } from './preview/BookItem';
import './preview/GuestQA.css';

export function BookPreview() {
    const [params] = useSearchParams();
    const keyword = (params.get('q') || '').trim();
    const requested = params.get('mode');
    const mode = ['semantic', 'hybrid'].includes(requested) ? requested : 'keyword';
    return <Catalog key={params.toString()} initialSearch={{ keyword, mode }} />;
}

function Catalog({ initialSearch }) {
    const search = useBookSearch(initialSearch);
    return (
        <>
            <PreviewHero>
                <CatalogSearch search={search} />
            </PreviewHero>
            <div className="library-width preview-content">
                {search.mode === 'qa'
                    ? <BookQA cover={BookCover} renderActions={previewActions} />
                    : <CatalogResults key={JSON.stringify([search.mode, search.field, search.keyword])}
                        search={search} renderActions={previewActions} />}
            </div>
        </>
    );
}

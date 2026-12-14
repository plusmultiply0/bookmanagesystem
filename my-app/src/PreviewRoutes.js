import { Navigate, Routes, Route } from 'react-router-dom';
import CollectionFrame from './components/CollectionFrame';
import { BookPreview } from './beforeLogin';
import { PreviewHotRanking } from './beforeLoginHot';
import './preview/Responsive.css';

export default function PreviewRoutes() {
    return (
        <CollectionFrame>
            <Routes>
                <Route path="books" element={<BookPreview />} />
                <Route path="hotRanking" element={<PreviewHotRanking />} />
                <Route path="*" element={<Navigate to="/preview/books" replace />} />
            </Routes>
        </CollectionFrame>
    );
}

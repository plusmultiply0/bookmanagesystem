import { Navigate, Routes, Route } from 'react-router-dom';
import LibraryFrame from './components/LibraryFrame';
import { BookPreview } from './beforeLogin';
import { PreviewHotRanking } from './beforeLoginHot';

export default function PreviewRoutes() {
    return (
        <LibraryFrame className="preview">
            <Routes>
                <Route path="books" element={<BookPreview />} />
                <Route path="hotRanking" element={<PreviewHotRanking />} />
                <Route path="*" element={<Navigate to="/preview/books" replace />} />
            </Routes>
        </LibraryFrame>
    );
}

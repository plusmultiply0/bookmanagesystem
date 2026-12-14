import { lazy } from 'react';
import { Routes, Route } from 'react-router-dom';
import { ProtectedRoute } from './other';
import { BookList } from './bookdata';
import { HotRanking } from './hotRanking';
import ReaderFrame from './member/ReaderFrame';
import './preview/Responsive.css';

const AccountRoutes = lazy(() => import('./AccountRoutes'));

export default function LibraryRoutes() {
  return (
    <Routes>
      <Route element={<ProtectedRoute><ReaderFrame /></ProtectedRoute>}>
        <Route path="/home/bookList" element={<BookList />} />
        <Route path="/home/hotRanking" element={<HotRanking />} />
      </Route>
      <Route path="*" element={<AccountRoutes />} />
    </Routes>
  );
}

import { lazy } from 'react';
import { Routes, Route } from 'react-router-dom';
import { ProtectedRoute } from './other';
import { BookList } from './bookdata';
import { HotRanking } from './hotRanking';
import ReaderFrame from './member/ReaderFrame';
import './preview/Responsive.css';

const Self = lazy(() => import('./self'));
const CollectList = lazy(() => import('./collect'));
const MessageBoard = lazy(() => import('./messageboard'));
const UserProfile = lazy(() => import('./selfusrprofile'));
const AccountRoutes = lazy(() => import('./AccountRoutes'));

export default function LibraryRoutes() {
  return (
    <Routes>
      <Route element={<ProtectedRoute><ReaderFrame /></ProtectedRoute>}>
        <Route path="/home/bookList" element={<BookList />} />
        <Route path="/home/hotRanking" element={<HotRanking />} />
        <Route path="/home/collectList" element={<CollectList />} />
        <Route path="/home/userProfile" element={<UserProfile />} />
      </Route>
      <Route path="/home/self" element={<ProtectedRoute><Self /></ProtectedRoute>} />
      <Route path="/home/messageBoard" element={<ProtectedRoute><MessageBoard /></ProtectedRoute>} />
      <Route path="*" element={<AccountRoutes />} />
    </Routes>
  );
}

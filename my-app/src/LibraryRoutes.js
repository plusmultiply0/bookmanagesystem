import { lazy } from 'react';
import { Routes, Route } from 'react-router-dom';
import { ProtectedRoute } from './other';
import { BookList } from './bookdata';
import { HotRanking } from './hotRanking';
import ReaderFrame from './member/ReaderFrame';
import './preview/Responsive.css';

const LoanCenter = lazy(() => import('./loans/LoanCenter'));
const Self = lazy(() => import('./self'));
const CollectList = lazy(() => import('./collect'));
const MessageBoard = lazy(() => import('./messageboard'));
const UserProfile = lazy(() => import('./selfusrprofile'));
const AccountRoutes = lazy(() => import('./AccountRoutes'));
const AdminCenter = lazy(() => import('./admin/AdminCenter'));

export default function LibraryRoutes() {
  return (
    <Routes>
      <Route element={<ProtectedRoute><ReaderFrame /></ProtectedRoute>}>
        <Route path="/home/bookList" element={<BookList />} />
        <Route path="/home/hotRanking" element={<HotRanking />} />
        <Route path="/home/collectList" element={<CollectList />} />
        <Route path="/home/userProfile" element={<UserProfile />} />
      </Route>
      <Route path="/home/borrowList" element={<ProtectedRoute><LoanCenter page="borrowList" /></ProtectedRoute>} />
      <Route path="/home/borrowHistory" element={<ProtectedRoute><LoanCenter page="borrowHistory" /></ProtectedRoute>} />
      <Route path="/home/defaultRecord" element={<ProtectedRoute><LoanCenter page="defaultRecord" /></ProtectedRoute>} />
      <Route path="/home/self" element={<ProtectedRoute><Self /></ProtectedRoute>} />
      <Route path="/home/messageBoard" element={<ProtectedRoute><MessageBoard /></ProtectedRoute>} />
      <Route path="/home/admin" element={<ProtectedRoute><AdminCenter page="overview" /></ProtectedRoute>} />
      <Route path="/home/bookManage" element={<ProtectedRoute><AdminCenter page="catalog" /></ProtectedRoute>} />
      <Route path="/home/stockManage" element={<ProtectedRoute><AdminCenter page="stock" /></ProtectedRoute>} />
      <Route path="/home/overdueManage" element={<ProtectedRoute><AdminCenter page="overdue" /></ProtectedRoute>} />
      <Route path="/home/indexManage" element={<ProtectedRoute><AdminCenter page="indexes" /></ProtectedRoute>} />
      <Route path="/home/operationLogs" element={<ProtectedRoute><AdminCenter page="logs" /></ProtectedRoute>} />
      <Route path="/home/readerManage" element={<ProtectedRoute><AdminCenter page="readers" /></ProtectedRoute>} />
      <Route path="/home/infoCheck" element={<ProtectedRoute><AdminCenter page="review" /></ProtectedRoute>} />
      <Route path="*" element={<AccountRoutes />} />
    </Routes>
  );
}

import { lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import LandingPage from './components/LandingPage';
import './App.css';

const AuthPage = lazy(() => import('./components/AuthPage'));
const PermissionPage = lazy(() => import('./components/PermissionPage'));
const PreviewRoutes = lazy(() => import('./PreviewRoutes'));
const LibraryRoutes = lazy(() => import('./LibraryRoutes'));

export default function App() {
  return (
    <BrowserRouter>
      <Suspense fallback={<div className="page-loading" role="status">正在加载页面…</div>}>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/login" element={<AuthPage />} />
          <Route path="/register" element={<AuthPage register />} />
          <Route path="/permissionerror" element={<PermissionPage />} />
          <Route path="/preview/*" element={<PreviewRoutes />} />
          <Route path="*" element={<LibraryRoutes />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}

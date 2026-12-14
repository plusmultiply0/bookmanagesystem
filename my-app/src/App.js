import { lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import LandingPage from './components/LandingPage';
import './App.css';

const LibraryRoutes = lazy(() => import('./LibraryRoutes'));

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="*" element={
          <Suspense fallback={<div className="form" role="status">正在加载页面…</div>}>
            <LibraryRoutes />
          </Suspense>
        } />
      </Routes>
    </BrowserRouter>
  );
}

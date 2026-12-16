import { Routes, Route } from 'react-router-dom';
import Home from './home';
import { ProtectedRoute, PageNotFound } from './other'

export default function AccountRoutes() {
  return (
    <div className="form">
      <Routes>
        <Route path='/home' element={<ProtectedRoute><Home /></ProtectedRoute>}>
        </Route>
        <Route path='*' element={<PageNotFound/>}/>
      </Routes>
    </div>
  );
}

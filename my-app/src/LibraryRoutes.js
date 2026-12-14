import { Routes, Route, Outlet } from 'react-router-dom';
import Home from './home';
import { BorrowList, BorrowHistory } from './borrow';
import { BookList } from './bookdata';
import { CollectList } from './collect'
import { Self } from './self';
import { InfoCheck, ReaderManage } from './selfadmin'
import { UserProfile } from './selfusrprofile'
import { ProtectedRoute, ProtectResult, PageNotFound } from './other'
import { MessageBoard } from './messageboard'
import { DefaultRecord } from './defaultrecord'
import { HotRanking } from './hotRanking'
import ReaderFrame from './member/ReaderFrame';
import './preview/Responsive.css';

export default function LibraryRoutes() {
  return (
    <Routes>
      <Route element={<ProtectedRoute><ReaderFrame /></ProtectedRoute>}>
        <Route path="/home/bookList" element={<BookList />} />
      </Route>
      <Route element={<div className="form"><Outlet /></div>}>
        <Route path='/permissionerror' element={<ProtectResult/>}/>
        <Route path='/home' element={<ProtectedRoute><Home /></ProtectedRoute>}>
          <Route path='/home/hotRanking' element={<HotRanking />} />
          <Route path='/home/messageBoard' element={<MessageBoard />} />
          <Route path='/home/borrowList' element={<BorrowList/>}/>
          <Route path='/home/borrowHistory' element={<BorrowHistory />} />
          <Route path='/home/defaultRecord' element={<DefaultRecord />} />
          <Route path='/home/collectList' element={<CollectList />} />
          <Route path='/home/self' element={<Self/>}/>
          <Route path='/home/userProfile' element={<UserProfile />} />
          <Route path='/home/infoCheck' element={<InfoCheck />} />
          <Route path='/home/readerManage' element={<ReaderManage />} />
        </Route>
        <Route path='*' element={<PageNotFound/>}/>
      </Route>
    </Routes>
  );
}

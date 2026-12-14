import { Routes, Route } from 'react-router-dom';
import Home from './home';
import { BorrowList, BorrowHistory } from './borrow';
import { CollectList } from './collect'
import { Self } from './self';
import { InfoCheck, ReaderManage } from './selfadmin'
import { UserProfile } from './selfusrprofile'
import { ProtectedRoute, ProtectResult, PageNotFound } from './other'
import { MessageBoard } from './messageboard'
import { DefaultRecord } from './defaultrecord'

export default function AccountRoutes() {
  return (
    <div className="form">
      <Routes>
        <Route path='/permissionerror' element={<ProtectResult/>}/>
        <Route path='/home' element={<ProtectedRoute><Home /></ProtectedRoute>}>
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
      </Routes>
    </div>
  );
}

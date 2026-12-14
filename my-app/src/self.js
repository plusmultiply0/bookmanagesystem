import React, { useState, useEffect } from 'react';
import { message } from 'antd';

import axios from 'axios'
import CollectionFrame from './components/CollectionFrame';
import ReaderHeader from './member/ReaderHeader';

import { EditOutlined, SafetyOutlined } from '@ant-design/icons';
import ReadingStats from './profile/ReadingStats';
import ReaderLinks from './profile/ReaderLinks';
import Mottos from './profile/Mottos';
import ChangePassword from './profile/ChangePassword';
import EditProfile from './profile/EditProfile';
import ProfileDetails from './profile/ProfileDetails';
import './profile/Profile.css';
import Identity from './profile/Identity';

const baseUrl = 'http://127.0.0.1:5000/selfdata'

const Self = ()=>{
    const [info, setInfo] = useState({});
    const [dialog, setDialog] = useState(null);
    const [notice, holder] = message.useMessage();

    // 获取用户信息
    const self = window.localStorage.getItem('loggedUser')
    const admin = localStorage.getItem('admin') === 'true';
    const res = {"username":self}
    useEffect(() => {
        // console.log('self info')
        axios.get(baseUrl,{
            params:res
        }).then(response => {
            const data = response.data
            // console.log(data)
            setInfo(data)
            // console.log('info',data)
        })
    }, [])
    //只在第一次渲染时运行

    return(
        <>
            {holder}
            <Identity username={self} intro={info.intro} admin={admin}>
                <button className="preview-action primary" disabled={!info.username} onClick={() => setDialog('edit')}>
                    <EditOutlined aria-hidden="true" />编辑资料
                </button>
                <button className="preview-action" onClick={() => setDialog('password')}>
                    <SafetyOutlined aria-hidden="true" />账号安全
                </button>
            </Identity>
            <ChangePassword username={self} admin={admin} open={dialog === 'password'}
                onClose={() => setDialog(null)} onSaved={() => notice.success('密码已修改')} />
            <EditProfile info={info} open={dialog === 'edit'} onClose={() => setDialog(null)}
                onSaved={data => { setInfo(data); notice.success('资料已更新'); }} />
            <div className="library-width study-content">
                <ReadingStats username={self} />
                <div className="study-columns">
                    <div className="study-stack">
                        <ProfileDetails info={info}>
                            <button className="study-link" disabled={!info.username} onClick={() => setDialog('edit')}>
                                <EditOutlined aria-hidden="true" />编辑
                            </button>
                        </ProfileDetails>
                        <Mottos username={self} notice={notice} />
                    </div>
                    <ReaderLinks username={self} />
                </div>
            </div>
        </>
    );
}

export default function PersonalCenter() {
    return (
        <CollectionFrame header={<ReaderHeader />}>
            <Self />
        </CollectionFrame>
    );
}

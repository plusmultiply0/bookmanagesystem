import { useEffect, useState } from 'react';
import { EditOutlined, SafetyOutlined } from '@ant-design/icons';
import { message } from 'antd';
import { getProfile } from './api/profile';
import CollectionFrame from './components/CollectionFrame';
import ReaderHeader from './member/ReaderHeader';
import ChangePassword from './profile/ChangePassword';
import EditProfile from './profile/EditProfile';
import Identity from './profile/Identity';
import Mottos from './profile/Mottos';
import ProfileDetails from './profile/ProfileDetails';
import ReadingStats from './profile/ReadingStats';
import ReaderLinks from './profile/ReaderLinks';
import SectionState from './profile/SectionState';
import './profile/Profile.css';
import './profile/Responsive.css';

function Profile({ username, admin }) {
    const [info, setInfo] = useState(null);
    const [failed, setFailed] = useState(false);
    const [attempt, setAttempt] = useState(0);
    const [dialog, setDialog] = useState(null);
    const [notice, holder] = message.useMessage();

    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        setFailed(false);
        getProfile(username, signal).then(({ data }) => {
            if (data?.username !== username) throw new Error();
            if (!signal.aborted) setInfo(data);
        }).catch(() => {
            if (!signal.aborted) setFailed(true);
        });
        return () => controller.abort();
    }, [username, attempt]);

    return (
        <>
            {holder}
            <Identity username={username} intro={info?.intro} admin={admin}>
                <button className="preview-action primary" disabled={!info} onClick={() => setDialog('edit')}>
                    <EditOutlined aria-hidden="true" />编辑资料
                </button>
                <button className="preview-action" onClick={() => setDialog('password')}>
                    <SafetyOutlined aria-hidden="true" />账号安全
                </button>
            </Identity>
            <ChangePassword username={username} admin={admin} open={dialog === 'password'}
                onClose={() => setDialog(null)} onSaved={() => notice.success('密码已修改')} />
            {info && <EditProfile info={info} open={dialog === 'edit'} onClose={() => setDialog(null)}
                onSaved={data => { setInfo(data); notice.success('资料已更新'); }} />}
            <div className="library-width study-content">
                <ReadingStats username={username} />
                <div className="study-columns">
                    <div className="study-stack">
                        {info ? <ProfileDetails info={info}>
                            <button className="study-link" onClick={() => setDialog('edit')}>
                                <EditOutlined aria-hidden="true" />编辑
                            </button>
                        </ProfileDetails> : (
                            <section className="study-panel">
                                <header><h2>个人资料</h2></header>
                                <SectionState title="个人资料" failed={failed} retry={() => setAttempt(n => n + 1)} />
                            </section>
                        )}
                        <Mottos username={username} notice={notice} />
                    </div>
                    <ReaderLinks username={username} />
                </div>
            </div>
        </>
    );
}

export default function PersonalCenter() {
    const username = localStorage.getItem('loggedUser');
    return (
        <CollectionFrame header={<ReaderHeader />}>
            <Profile key={username} username={username} admin={localStorage.getItem('admin') === 'true'} />
        </CollectionFrame>
    );
}

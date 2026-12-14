import { useEffect, useState } from 'react';
import { EditOutlined, SafetyOutlined } from '@ant-design/icons';
import { message } from 'antd';
import ReadingJournal from './profile/ReadingJournal';
import useReaderList from './member/useReaderList';
import { getReaderCollections } from './api/books';
import { getHistory, getProfile } from './api/profile';
import CollectionFrame from './components/CollectionFrame';
import ReaderHeader from './member/ReaderHeader';
import AvatarEditor from './profile/AvatarEditor';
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
    const history = useReaderList(getHistory, username);
    const saved = useReaderList(getReaderCollections, username);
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
        <CollectionFrame header={<ReaderHeader avatar={info?.avatar} />}>
            {holder}
            {dialog === 'avatar' && <AvatarEditor avatar={info?.avatar} username={username}
                onClose={() => setDialog(null)} onSaved={avatar => {
                    setInfo(current => ({ ...current, avatar }));
                    setDialog(null);
                    notice.success(avatar ? '头像已更新' : '已恢复默认头像');
                }} />}
            <Identity username={username} intro={info?.intro} admin={admin} avatar={info?.avatar}
                onEditAvatar={info ? () => setDialog('avatar') : undefined}>
                <button className="preview-action primary" disabled={!info} onClick={() => setDialog('edit')}>
                    <EditOutlined aria-hidden="true" />编辑资料
                </button>
                <button className="preview-action" onClick={() => setDialog('password')}>
                    <SafetyOutlined aria-hidden="true" />账号安全
                </button>
            </Identity>
            <ChangePassword open={dialog === 'password'}
                onClose={() => setDialog(null)} onSaved={() => notice.success('密码已修改')} />
            {info && <EditProfile info={info} open={dialog === 'edit'} onClose={() => setDialog(null)}
                onSaved={data => { setInfo(current => ({ ...current, ...data })); notice.success('资料已更新'); }} />}
            <div className="library-width study-content">
                <ReadingStats username={username} history={history} saved={saved} />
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
                <ReadingJournal history={history} saved={saved} />
            </div>
        </CollectionFrame>
    );
}

export default function PersonalCenter() {
    const username = localStorage.getItem('loggedUser');
    return <Profile key={username} username={username} admin={localStorage.getItem('admin') === 'true'} />;
}

import { CameraOutlined } from '@ant-design/icons';
import './Identity.css';

export default function Identity({ username, intro, admin, avatar, onEditAvatar, children }) {
    return (
        <header className="study-banner">
            <div className="library-width">
                <div className="study-person">
                    <button type="button" className="study-avatar" onClick={onEditAvatar} disabled={!onEditAvatar}
                        aria-label="更换头像" title="更换头像" aria-haspopup="dialog">
                        {avatar ? <img src={avatar} alt="" /> : Array.from(username)[0]}
                        <CameraOutlined aria-hidden="true" />
                    </button>
                    <div className="study-identity">
                        <h1><span>{username}</span><small>{admin ? '管理员' : '读者'}</small></h1>
                        <p>{intro?.trim() || '在这里，记录你的阅读时光。'}</p>
                        <div className="study-actions">{children}</div>
                    </div>
                </div>
            </div>
        </header>
    );
}

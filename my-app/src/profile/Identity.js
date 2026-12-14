import './Identity.css';

export default function Identity({ username, intro, admin, children }) {
    return (
        <header className="study-banner">
            <div className="library-width">
                <div className="study-person">
                    <div className="study-avatar" aria-hidden="true">{Array.from(username)[0]}</div>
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

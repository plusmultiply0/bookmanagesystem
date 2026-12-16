import { ArrowLeftOutlined, ArrowRightOutlined, LockOutlined, ReadOutlined } from '@ant-design/icons';
import { Link } from 'react-router-dom';
import bridge from '../images/academy-bridge.webp';
import LibraryFrame, { LibraryBrand } from './LibraryFrame';
import './PermissionPage.css';

export default function PermissionPage({ adminOnly = false }) {
    const signedIn = adminOnly || (localStorage.getItem('loggedUser') && localStorage.getItem('loggedToken'));
    const title = adminOnly ? '需要管理员权限' : signedIn ? '当前账号无权访问' : '请先登录';
    const header = (
        <header className="library-header">
            <div className="library-width permission-bar">
                <LibraryBrand />
                <Link to="/"><ArrowLeftOutlined aria-hidden="true" />返回首页</Link>
            </div>
        </header>
    );

    return (
        <LibraryFrame className="permission-page" header={header}>
            <section className="library-width permission-content" aria-labelledby="access-title">
                <div className="permission-copy">
                    <div className="permission-kicker"><LockOutlined aria-hidden="true" />访问受限</div>
                    <h1 id="access-title">{title}</h1>
                    <p>{adminOnly ? '你正在使用读者账号。可返回馆藏继续浏览，或使用管理员账号登录。'
                        : signedIn ? '你可以返回馆藏继续浏览，或切换到有访问权限的账号。'
                            : '登录后即可访问此页面，也可以先以访客身份浏览馆藏。'}</p>
                    <div className="permission-actions">
                        {signedIn ? <>
                            <Link to="/home/bookList" replace><ReadOutlined aria-hidden="true" />返回馆藏</Link>
                            <Link to="/login" state={{ adminLogin: adminOnly }}>
                                {adminOnly ? '管理员登录' : '切换账号'}
                            </Link>
                        </> : <>
                            <Link to="/login" replace>前往登录<ArrowRightOutlined aria-hidden="true" /></Link>
                            <Link to="/preview/books"><ReadOutlined aria-hidden="true" />访客浏览</Link>
                        </>}
                    </div>
                    {!signedIn && <p className="permission-register">还没有读者账号？<Link to="/register">立即注册</Link></p>}
                </div>
                <div className="permission-window" aria-hidden="true">
                    <img src={bridge} alt="" width="1536" height="1024" />
                    <span>藏書</span>
                </div>
            </section>
        </LibraryFrame>
    );
}

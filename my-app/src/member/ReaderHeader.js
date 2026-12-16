import { Dropdown } from 'antd';
import {
    AuditOutlined, CommentOutlined, DownOutlined, FileTextOutlined, HistoryOutlined,
    LogoutOutlined, ReadOutlined, TeamOutlined, UserOutlined, DashboardOutlined,
} from '@ant-design/icons';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { LibraryBrand } from '../components/LibraryFrame';
import logout from '../utils/logout';
import Notifications from './Notifications';
import './ReaderHeader.css';

function entry(path, label, icon) {
    return { key: path, icon, label: <Link to={'/home/' + path}>{label}</Link> };
}

export default function ReaderHeader({ avatar, inLoans }) {
    const navigate = useNavigate();
    const username = localStorage.getItem('loggedUser');
    const admin = localStorage.getItem('admin') === 'true';
    const items = [
        entry('self', '个人中心', <UserOutlined />),
        entry('userProfile', '个性推荐', <ReadOutlined />),
        entry('borrowHistory', '借阅历史', <HistoryOutlined />),
        entry('defaultRecord', '图书违约', <FileTextOutlined />),
        entry('messageBoard', '留言板', <CommentOutlined />),
        ...(admin ? [
            { type: 'divider' },
            entry('admin', '管理中心', <DashboardOutlined />),
            entry('infoCheck', '信息审核', <AuditOutlined />),
            entry('readerManage', '读者管理', <TeamOutlined />),
        ] : []),
        { type: 'divider' },
        { key: 'logout', label: '退出登录', icon: <LogoutOutlined />, onClick() {
            logout();
            navigate('/', { replace: true });
        } },
    ];
    return (
        <header className="library-header">
            <div className="library-width library-topbar reader-nav">
                <LibraryBrand to="/home" />
                <nav aria-label="读者导航">
                    <NavLink to="/home/bookList">馆藏浏览</NavLink>
                    <NavLink to="/home/hotRanking">热门排行</NavLink>
                    {inLoans ? <Link to="/home/borrowList" aria-current="location">我的借阅</Link>
                        : <NavLink to="/home/borrowList">我的借阅</NavLink>}
                    <NavLink to="/home/collectList">我的收藏</NavLink>
                </nav>
                <div className="reader-actions">
                <Notifications key={username} />
                <Dropdown trigger={['click']} placement="bottomRight" menu={{ items }}>
                    <button type="button" className="reader-menu" aria-haspopup="menu" title={username}>
                        <span className="reader-avatar">{avatar ? <img src={avatar} alt="" /> : <UserOutlined />}</span>
                        <span className="reader-identity">
                            <strong>{username}</strong>
                            <small>{admin ? '管理员' : '读者'}</small>
                        </span>
                        <DownOutlined aria-hidden="true" />
                    </button>
                </Dropdown>
                </div>
            </div>
        </header>
    );
}

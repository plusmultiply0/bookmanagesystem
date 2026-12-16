import { lazy, Suspense, useEffect, useState } from 'react';
import { Link, NavLink, useNavigate, useSearchParams } from 'react-router-dom';
import {
    AppstoreOutlined, AuditOutlined, BookOutlined, LogoutOutlined, TeamOutlined,
    ReloadOutlined, SwapOutlined, ReadOutlined, InboxOutlined, ClockCircleOutlined,
    FileSearchOutlined, HistoryOutlined,
} from '@ant-design/icons';
import { ConfigProvider } from 'antd';
import logout from '../utils/logout';
import PermissionPage from '../components/PermissionPage';
import Overview from './Overview';
import Readers from './Readers';
import Catalog from './Catalog';
import { Stock, Overdue } from './Operations';
import { IndexMonitor, OperationLogs } from './System';
import './Admin.css';
import './Operations.css';
import './System.css';

const Review = lazy(() => import('../selfadmin').then(m => ({ default: m.InfoCheck })));
const pages = {
    overview: ['/home/admin', '数据概览', AppstoreOutlined],
    catalog: ['/home/bookManage', '馆藏管理', ReadOutlined],
    stock: ['/home/stockManage', '库存管理', InboxOutlined],
    overdue: ['/home/overdueManage', '逾期管理', ClockCircleOutlined],
    readers: ['/home/readerManage', '读者管理', TeamOutlined],
    review: ['/home/infoCheck', '信息审核', AuditOutlined],
    indexes: ['/home/indexManage', '索引监控', FileSearchOutlined],
    logs: ['/home/operationLogs', '操作日志', HistoryOutlined],
};
const liveOnly = ['review', 'indexes', 'logs'];

export default function AdminCenter({ page }) {
    const [params, setParams] = useSearchParams();
    const navigate = useNavigate();
    const [revision, refresh] = useState(0);
    const sample = !liveOnly.includes(page) && params.get('source') === 'sample';
    const source = sample ? 'sample' : 'live';
    const suffix = sample ? '?source=sample' : '';
    useEffect(() => { window.scrollTo(0, 0); }, [page, source]);
    if (localStorage.getItem('admin') !== 'true') return <PermissionPage adminOnly />;
    const username = localStorage.getItem('loggedUser');
    return (
        <ConfigProvider theme={{ token: { colorPrimary: '#17634f', borderRadius: 7 } }}>
            <div className="admin-shell">
                <aside className="admin-aside">
                    <Link className="admin-brand" to={'/home/admin' + suffix}>
                        <img alt="" src={process.env.PUBLIC_URL + '/library.svg'} />
                        <span>图书管理系统<small>管理中心</small></span>
                    </Link>
                    <nav aria-label="管理中心">
                        {Object.entries(pages).map(([id, [url, title, Icon]]) =>
                            <NavLink key={id} to={url + (liveOnly.includes(id) ? '' : suffix)}>
                                <Icon />{title}
                            </NavLink>)}
                    </nav>
                    <div className="admin-tools">
                        <Link to="/home/bookList" title="返回读者端"><BookOutlined /><span>返回读者端</span></Link>
                        <button title="退出登录" onClick={() => { logout(); navigate('/', { replace: true }); }}>
                            <LogoutOutlined /><span>退出登录</span>
                        </button>
                    </div>
                </aside>
                <main className="admin-content">
                    <header className="admin-head">
                        <div><h1>{pages[page][1]}</h1><span className="admin-stamp" aria-hidden="true">馆务</span></div>
                        <div className="admin-controls">
                            {page !== 'review' && <>
                                {!liveOnly.includes(page) && <label className={'admin-source ' + source}>
                                    <SwapOutlined />
                                    <select aria-label="数据来源" value={source}
                                        onChange={e => setParams(e.target.value === 'sample' ? { source: 'sample' } : {})}>
                                        <option value="live">日常馆藏</option>
                                        <option value="sample">模拟数据 · 只读</option>
                                    </select>
                                </label>}
                                <button title="刷新数据" aria-label="刷新数据" onClick={() => refresh(n => n + 1)}><ReloadOutlined /></button>
                            </>}
                            <Link to="/home/self" className="admin-who" title="个人中心">
                                <b>{username.slice(0, 1).toUpperCase()}</b><span>{username}<small>管理员</small></span>
                            </Link>
                        </div>
                    </header>
                    {page === 'overview' && <Overview key={source} source={source} revision={revision} />}
                    {page === 'catalog' && <Catalog key={source} source={source} revision={revision} />}
                    {page === 'stock' && <Stock key={source} source={source} revision={revision} />}
                    {page === 'overdue' && <Overdue key={source} source={source} revision={revision} />}
                    {page === 'indexes' && <IndexMonitor revision={revision} />}
                    {page === 'logs' && <OperationLogs revision={revision} />}
                    {page === 'readers' && <Readers key={source} source={source} revision={revision} />}
                    {page === 'review' && <section className="admin-review">
                        <Suspense fallback={<p>正在读取审核记录…</p>}><Review /></Suspense>
                    </section>}
                </main>
            </div>
        </ConfigProvider>
    );
}

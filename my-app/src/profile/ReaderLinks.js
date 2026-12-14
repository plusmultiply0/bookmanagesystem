import { BookOutlined, CommentOutlined, FileTextOutlined, HeartOutlined, HistoryOutlined,
    RightOutlined, AppstoreOutlined, CompassOutlined } from '@ant-design/icons';
import { Link } from 'react-router-dom';
import useReaderList from '../member/useReaderList';
import { getInterests } from '../api/profile';
import SectionState from './SectionState';
import './ReaderLinks.css';

const links = [
    ['borrowHistory', '借阅历史', HistoryOutlined],
    ['defaultRecord', '图书违约', FileTextOutlined],
    ['collectList', '我的收藏', HeartOutlined],
    ['messageBoard', '留言板', CommentOutlined],
];

export default function ReaderLinks({ username }) {
    const { items, failed, retry } = useReaderList(getInterests, username);
    const tags = items?.filter(Boolean).slice(0, 3);
    return (
        <aside className="study-stack">
            <section className="study-panel study-tastes">
                <header><h2><CompassOutlined aria-hidden="true" />我的阅读偏好</h2></header>
                {!items && <SectionState title="阅读偏好" failed={failed} retry={retry} />}
                {tags && (tags.length
                    ? <ul>{tags.map(tag => <li key={tag}>{tag}</li>)}</ul>
                    : <p className="study-empty">借阅或收藏喜欢的图书后，这里会显示你的阅读偏好。</p>)}
                <Link className="study-link" to="/home/userProfile">
                    <BookOutlined aria-hidden="true" />查看个性推荐
                    <RightOutlined aria-hidden="true" />
                </Link>
            </section>
            <section className="study-panel">
                <header><h2><AppstoreOutlined aria-hidden="true" />常用功能</h2></header>
                <nav className="study-shortcuts" aria-label="常用功能">
                    {links.map(([route, label, Icon]) => (
                        <Link key={route} to={'/home/' + route}><Icon aria-hidden="true" />{label}</Link>
                    ))}
                </nav>
            </section>
        </aside>
    );
}

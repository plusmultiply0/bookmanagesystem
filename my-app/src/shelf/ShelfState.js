import { Link } from 'react-router-dom';
import { HeartOutlined, ReadOutlined } from '@ant-design/icons';
import ResultState from '../preview/ResultState';

export default function ShelfState({ books, failed, retry, clear }) {
    if (failed) return <ResultState message="暂时无法加载收藏，请稍后重试" retry={retry} />;
    if (!books) return <ResultState loading message="正在整理你的收藏…" />;
    if (books.length) return <ResultState message="没有匹配的收藏图书" clear={clear} />;
    return (
        <div className="preview-status shelf-empty" role="status">
            <HeartOutlined aria-hidden="true" />
            <h2>书架还是空的</h2>
            <p>浏览馆藏时点一下书封旁的爱心，就能在这里找到它。</p>
            <Link className="preview-action primary" to="/home/bookList"><ReadOutlined />浏览馆藏</Link>
        </div>
    );
}

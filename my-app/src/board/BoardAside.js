import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRightOutlined, BarChartOutlined, BookOutlined, BulbOutlined, CommentOutlined, DownOutlined,
    ReadOutlined, UserOutlined } from '@ant-design/icons';
import './BoardAside.css';

export default function BoardAside({ comments, username }) {
    const [expanded, setExpanded] = useState(false);
    const counts = [
        ['全部留言', comments?.length],
        ['我的留言', comments?.filter(post => post.fromId === username).length],
        ['全部回复', comments?.reduce((total, post) => total + (post.child?.length || 0), 0)],
    ];
    return (
        <aside className="board-side" aria-label="留言板信息">
            <button className="board-side-toggle" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
                留言须知与概览<DownOutlined aria-hidden="true" />
            </button>
            <section className="board-panel board-guide">
                <h2><ReadOutlined aria-hidden="true" />留言须知</h2>
                <ul>
                    <li><BookOutlined aria-hidden="true" />推荐新书时，请写明书名和作者，方便馆员查找。</li>
                    <li><BulbOutlined aria-hidden="true" />反馈问题时，可以附上一张截图，记得遮住个人信息。</li>
                    <li><CommentOutlined aria-hidden="true" />欢迎不同的阅读感受，请友善交流。</li>
                </ul>
            </section>
            <section className="board-panel board-summary">
                <h2><BarChartOutlined aria-hidden="true" />留言概览</h2>
                <dl>
                    {counts.map(([key, count]) => (
                        <div key={key}><dt>{key}</dt><dd>{count ?? '—'}</dd></div>
                    ))}
                </dl>
                <Link to="/home/bookList"><BookOutlined aria-hidden="true" />浏览馆藏<ArrowRightOutlined /></Link>
                <Link to="/home/self"><UserOutlined aria-hidden="true" />个人中心<ArrowRightOutlined /></Link>
            </section>
        </aside>
    );
}

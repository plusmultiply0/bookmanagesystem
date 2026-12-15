import { lazy, Suspense, useMemo, useState } from 'react';
import { BookOutlined, FireOutlined, ReadOutlined, ReloadOutlined, UserOutlined } from '@ant-design/icons';
import { Link, useOutletContext } from 'react-router-dom';
import { getCategories, topInterests } from './api/profile';
import RecommendationShelf from './recommend/RecommendationShelf';
import useReaderList from './member/useReaderList';
import SectionState from './profile/SectionState';
import './recommend/Recommendations.css';

const CategoryCharts = lazy(() => import('./recommend/CategoryCharts'));

function FirstRead() {
    return (
        <div className="taste-guide">
            <ReadOutlined aria-hidden="true" />
            <h3>从一本喜欢的书开始</h3>
            <p>借阅或收藏图书后，这里会展示你的阅读类别。</p>
            <div>
                <Link className="preview-action primary" to="/home/bookList">
                    <BookOutlined aria-hidden="true" />浏览馆藏
                </Link>
                <Link className="preview-action" to="/home/hotRanking">
                    <FireOutlined aria-hidden="true" />热门排行
                </Link>
            </div>
        </div>
    );
}

export default function UserProfile() {
    const { username, revisions } = useOutletContext();
    const [generation, setGeneration] = useState(0);
    const [baseline, setBaseline] = useState(revisions);
    const changed = revisions.borrow !== baseline.borrow || revisions.collect !== baseline.collect;
    const { items, failed, retry } = useReaderList(getCategories, username);
    const tags = useMemo(() => topInterests(items), [items]);

    return (
        <>
            <header className="taste-banner">
                <div className="library-width library-copy">
                    <h1>个性推荐<span aria-hidden="true">薦讀</span></h1>
                    <p>从你的阅读兴趣中，<span>发现下一本好书。</span></p>
                </div>
            </header>
            <div className="library-width preview-content taste-content">
                <section className="taste-panel" aria-labelledby="taste-title">
                    <header className="taste-heading">
                        <h2 id="taste-title"><UserOutlined aria-hidden="true" />我的阅读画像</h2>
                        {tags?.length > 0 && (
                            <ul className="taste-tags" aria-label="偏好类别">
                                {tags.map(tag => <li className="taste-tone" key={tag}>{tag}</li>)}
                            </ul>
                        )}
                        {items && <button className="preview-action" onClick={() => {
                            setBaseline(revisions);
                            setGeneration(n => n + 1);
                            retry();
                        }}>
                            <ReloadOutlined aria-hidden="true" />重新生成
                        </button>}
                    </header>
                    {!items && <SectionState title="阅读画像" failed={failed} retry={retry} />}
                    {items && changed && <p className="taste-update" role="status">
                        借阅或收藏有更新，重新生成即可查看最新偏好。
                    </p>}
                    {items?.length > 0 && (
                        <Suspense fallback={<SectionState title="类别分析" />}>
                            <CategoryCharts categories={items} />
                        </Suspense>
                    )}
                    {items?.length === 0 && <FirstRead />}
                </section>
                <RecommendationShelf key={generation} />
            </div>
        </>
    );
}

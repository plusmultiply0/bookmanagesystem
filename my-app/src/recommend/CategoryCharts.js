import { memo, useState } from 'react';
import { DownOutlined, UpOutlined } from '@ant-design/icons';
import './CategoryCharts.css';

function Distribution({ categories }) {
    const [expanded, setExpanded] = useState(false);
    const total = categories.reduce((sum, item) => sum + item.value, 0);
    const visible = expanded ? categories : categories.slice(0, 5);

    return (
        <section className="taste-distribution" aria-labelledby="distribution-title">
            <header>
                <h3 id="distribution-title">阅读类别分布</h3>
                <small>借阅与收藏共 {total} 次</small>
            </header>
            <ol className="taste-bars">
                {visible.map(({ type, value }) => {
                    const share = (value / total * 100).toFixed(1) + '%';
                    return (
                        <li className="taste-tone" key={type} title={type + ' · ' + value + ' 次 · ' + share}>
                            <span>{type}</span>
                            <span className="taste-track" aria-hidden="true">
                                <i style={{ width: value / categories[0].value * 100 + '%' }} />
                            </span>
                            <span>{value} 次</span>
                            <span>{share}</span>
                        </li>
                    );
                })}
            </ol>
            {categories.length > 5 && (
                <button aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
                    {expanded ? <>收起类别 <UpOutlined aria-hidden="true" /></> :
                        <>查看全部 {categories.length} 类 <DownOutlined aria-hidden="true" /></>}
                </button>
            )}
        </section>
    );
}

function WordCloud({ categories }) {
    return (
        <section className="taste-cloud" aria-labelledby="cloud-title">
            <header>
                <h3 id="cloud-title">阅读偏好词云</h3>
                <small>字号越大，记录越多</small>
            </header>
            <ul>
                {categories.slice(0, 9).map(({ type, value }) => (
                    <li className="taste-tone" key={type} title={type + ' · ' + value + ' 次'}
                        style={{ '--weight': value / categories[0].value }}>
                        {type}
                    </li>
                ))}
            </ul>
        </section>
    );
}

export default memo(function CategoryCharts({ categories }) {
    return (
        <div className="taste-charts">
            <Distribution categories={categories} />
            <WordCloud categories={categories} />
        </div>
    );
});

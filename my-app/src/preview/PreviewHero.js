import './Preview.css';

export default function PreviewHero({ ranking = false, children }) {
    return (
        <header className={'preview-hero' + (ranking ? ' is-ranking' : '')}>
            <div className="library-width library-copy">
                <h1>
                    {ranking ? '热门排行' : '馆藏浏览'}
                    <span aria-hidden="true">{ranking ? '風雅' : '藏書'}</span>
                </h1>
                {ranking && <p>看看大家最近都在读什么。</p>}
                {children}
            </div>
        </header>
    );
}

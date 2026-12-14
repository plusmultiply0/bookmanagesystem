import { Link } from 'react-router-dom';
import landscape from '../images/book-landscape.webp';
import LibrarySearch from './LibrarySearch';
import LibraryShelves from './LibraryShelves';
import './LandingPage.css';

function LibraryHeader() {
    return (
        <header className="library-header">
            <div className="library-width library-topbar">
                <Link className="library-brand" to="/">
                    <img src={`${process.env.PUBLIC_URL}/library.svg`} alt="" width="44" height="40" />
                    图书管理系统
                </Link>
                <nav aria-label="主导航">
                    <Link to="/" aria-current="page">首页</Link>
                    <Link to="/preview/books">馆藏浏览</Link>
                    <Link to="/preview/hotRanking">热门排行</Link>
                </nav>
                <div className="library-account">
                    <Link to="/login">登录</Link>
                    <Link to="/register">注册</Link>
                </div>
            </div>
        </header>
    );
}

export default function LandingPage() {
    return (
        <div className="library-landing">
            <LibraryHeader />
            <main>
                <section className="library-hero" aria-labelledby="library-title">
                    <div className="library-width library-intro">
                        <div className="library-copy">
                            <h1 id="library-title">书中自有山海<span aria-hidden="true">藏書</span></h1>
                            <p>自由探索馆藏，发现下一本心仪好书。</p>
                            <LibrarySearch />
                        </div>
                        <img className="library-art" src={landscape} alt="" width="1536" height="1024" />
                    </div>
                </section>
                <LibraryShelves />
            </main>
            <footer>图书管理系统 © 2023 ZJC</footer>
        </div>
    );
}

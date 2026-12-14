import { Link, NavLink } from 'react-router-dom';
import './LandingPage.css';

export function LibraryBrand({ to = '/' }) {
    return (
        <Link className="library-brand" to={to}>
            <img src={`${process.env.PUBLIC_URL}/library.svg`} alt="" width="44" height="40" />
            图书管理系统
        </Link>
    );
}

function LibraryHeader() {
    return (
        <header className="library-header">
            <div className="library-width library-topbar">
                <LibraryBrand />
                <nav aria-label="主导航">
                    <NavLink to="/" end>首页</NavLink>
                    <NavLink to="/preview/books" end>馆藏浏览</NavLink>
                    <NavLink to="/preview/hotRanking" end>热门排行</NavLink>
                </nav>
                <div className="library-account">
                    <Link to="/login">登录</Link>
                    <Link to="/register">注册</Link>
                </div>
            </div>
        </header>
    );
}

export default function LibraryFrame({ children, className = '', header = <LibraryHeader /> }) {
    return (
        <div className={`library-landing ${className}`}>
            {header}
            <main>{children}</main>
            <footer>图书管理系统 © 2023 ZJC</footer>
        </div>
    );
}

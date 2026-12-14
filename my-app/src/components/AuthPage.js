import { ConfigProvider } from 'antd';
import { ArrowLeftOutlined, ReadOutlined } from '@ant-design/icons';
import { Link } from 'react-router-dom';
import LoginForm from '../loginForm';
import RegisterForm from '../registerForm';
import pavilion from '../images/reading-pavilion.webp';
import bridge from '../images/academy-bridge.webp';
import './AuthPage.css';

const theme = {
    token: {
        colorPrimary: '#185441',
        colorText: '#163e34',
        colorTextSecondary: '#5a6b63',
        colorBorder: '#cdd8cf',
        colorError: '#b13e2b',
        colorLink: '#185441',
        controlHeight: 44,
        borderRadius: 8,
        fontSize: 15,
        fontFamily: '"PingFang SC", "Microsoft YaHei", sans-serif',
    },
};

export default function AuthPage({ register = false }) {
    // CSS 变量中的相对路径会从打包后的样式表目录解析，先统一为当前页面下的完整地址。
    const picture = new URL(register ? bridge : pavilion, document.baseURI).href;
    return (
        <ConfigProvider theme={theme}>
            <div className="library-auth" style={{ '--auth-picture': `url("${picture}")` }}>
                <header className="library-header">
                    <div className="library-width auth-topbar">
                        <Link className="library-brand" to="/">
                            <img src={`${process.env.PUBLIC_URL}/library.svg`} alt="" width="44" height="40" />
                            图书管理系统
                        </Link>
                        <nav aria-label="快捷导航">
                            <Link to="/preview/books"><ReadOutlined aria-hidden="true" /> 访客浏览</Link>
                            <Link to="/"><ArrowLeftOutlined aria-hidden="true" /> 返回首页</Link>
                        </nav>
                    </div>
                </header>
                <main className="library-width auth-main">
                    <figure className="auth-landscape">
                        <img src={picture} alt="" width="1536" height="1024" />
                        <figcaption>
                            {register ? '从第一本书开始，遇见更好的自己' : '书中自有山海，卷里别有乾坤'}
                        </figcaption>
                    </figure>
                    <div className="auth-card">
                        {register ? <RegisterForm /> : <LoginForm />}
                    </div>
                </main>
            </div>
        </ConfigProvider>
    );
}

import { LockOutlined, ReadOutlined, SafetyCertificateOutlined, UserOutlined } from '@ant-design/icons';
import { Alert, Button, Form, Input, Radio } from 'antd';
import axios from 'axios';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { baseURL } from './api/books';
import { saveChat } from './api/chat';
import LoginChallenge from './components/puzzle/LoginChallenge';

function remainingSeconds() {
    const until = Number(localStorage.getItem('lockoutTime'));
    return Math.max(0, Math.ceil((until - Date.now()) / 1000)) || 0;
}

export default function LoginForm() {
    const navigate = useNavigate();
    const { state, search } = useLocation();
    const registeredName = state?.registeredName;
    const request = useRef(null);
    const [form] = Form.useForm();
    const [identity, setIdentity] = useState(null);
    const [pending, setPending] = useState(false);
    const [error, setError] = useState(new URLSearchParams(search).has('expired')
        ? '登录已失效，请重新登录' : '');
    const [seconds, setSeconds] = useState(remainingSeconds);
    const locked = seconds > 0;

    useEffect(() => () => request.current?.abort(), []);

    useEffect(() => {
        function syncLock() {
            const left = remainingSeconds();
            setSeconds(left);
            if (left) {
                setIdentity(null);
                setError('');
            } else {
                localStorage.removeItem('lockoutTime');
            }
        }
        function handleStorage(event) {
            if (event.key === 'lockoutTime') syncLock();
        }
        syncLock();
        window.addEventListener('storage', handleStorage);
        const timer = locked && window.setInterval(syncLock, 1000);
        return () => {
            if (timer) window.clearInterval(timer);
            window.removeEventListener('storage', handleStorage);
        };
    }, [locked]);

    const lock = useCallback((wait = 30) => {
        setIdentity(null);
        localStorage.setItem('lockoutTime', String(Date.now() + wait * 1000));
        setSeconds(wait);
    }, []);

    function onFinish({ username, isAdmin }) {
        if (identity || request.current || locked || remainingSeconds()) return;
        setError('');
        setIdentity({ username, isAdmin });
    }

    async function submitLogin(captchaToken) {
        setIdentity(null);
        const values = form.getFieldsValue();
        if (request.current || locked || remainingSeconds() || !captchaToken ||
            values.username !== identity?.username || values.isAdmin !== identity?.isAdmin) return;
        request.current = new AbortController();
        const { signal } = request.current;
        setPending(true);
        setError('');
        try {
            const { data } = await axios.post(baseURL + '/login', { ...values, captchaToken }, { timeout: 15000, signal });
            if (signal.aborted) return;
            if (!data?.access_token) throw new Error('登录响应缺少令牌');
            saveChat(null);
            localStorage.setItem('loggedToken', data.access_token);
            localStorage.setItem('loggedUser', data.username || values.username);
            if (values.isAdmin) localStorage.setItem('admin', 'true');
            else localStorage.removeItem('admin');
            navigate(values.isAdmin ? '/home/admin' : '/home/bookList', { replace: true });
        } catch (exception) {
            if (signal.aborted) return;
            if (exception.response?.status === 429) {
                const { kind, retryAfter } = exception.response.data;
                if (kind === 'credentials') lock(retryAfter);
                else setError(`请求过于频繁，请在 ${retryAfter} 秒后重试`);
                return;
            }
            if (exception.response?.status === 403) {
                setError('验证已失效，请重新登录');
                return;
            }
            if (exception.response?.status !== 401) {
                setError('登录服务暂时不可用，请稍后重试');
                return;
            }
            setError(`用户名或密码错误，请核对登录身份。还可尝试 ${exception.response.data.remaining} 次`);
        } finally {
            request.current = null;
            if (!signal.aborted) setPending(false);
        }
    }

    return (
        <Form
            form={form}
            onValuesChange={() => setIdentity(null)}
            name="normal_login"
            className="loginform"
            layout="vertical"
            requiredMark={false}
            initialValues={{ isAdmin: state?.adminLogin === true, username: registeredName }}
            disabled={pending}
            onFinish={onFinish}
        >
            <h1 className="auth-title">欢迎回来</h1>
            <Form.Item name="isAdmin" className="auth-role">
                <Radio.Group aria-label="登录身份">
                    <Radio.Button value={false}><ReadOutlined aria-hidden="true" /> 读者登录</Radio.Button>
                    <Radio.Button value={true}><SafetyCertificateOutlined aria-hidden="true" /> 管理员登录</Radio.Button>
                </Radio.Group>
            </Form.Item>
            <Form.Item
                name="username"
                label="用户名"
                rules={[{ required: true, whitespace: true, message: '请输入用户名' }]}
            >
                <Input prefix={<UserOutlined aria-hidden="true" />} placeholder="请输入用户名" autoComplete="username" />
            </Form.Item>
            <Form.Item
                name="password"
                label="密码"
                rules={[{ required: true, message: '请输入密码' }]}
            >
                <Input.Password prefix={<LockOutlined aria-hidden="true" />} placeholder="请输入密码" autoFocus={Boolean(registeredName)} autoComplete="current-password" />
            </Form.Item>
            <LoginChallenge identity={identity} onLock={lock}
                onCancel={() => setIdentity(null)} onVerified={submitLogin} />
            {locked ? (
                <Alert type="warning" showIcon message={`连续 3 次登录失败，请在 ${seconds} 秒后重试`} />
            ) : error && <Alert type="error" message={error} showIcon />}
            <Button className="auth-submit" block type="primary" htmlType="submit" disabled={locked} loading={pending}>
                登录
            </Button>
            <p className="auth-alternate">还没有读者账号？ <Link to="/register">立即注册</Link></p>
        </Form>
    );
}

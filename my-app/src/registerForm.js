import { CheckCircleFilled, LockOutlined, UserOutlined } from '@ant-design/icons';
import { Alert, Button, Checkbox, Form, Input, Modal, Select } from 'antd';
import axios from 'axios';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { baseURL } from './api/books';
import './components/Registration.css';

function PasswordStrength({ password = '' }) {
    if (!password) return null;
    const types = [/[a-z]/, /[A-Z]/, /\d/, /[^a-zA-Z\d\s]/].filter(pattern => pattern.test(password)).length;
    const level = password.length < 8 || types < 2 ? 1 : password.length >= 12 && types >= 3 ? 3 : 2;
    return (
        <span className="password-strength" data-level={level} role="status">
            <span aria-hidden="true"><i /><i /><i /></span>
            密码强度{['', '较弱', '中等', '较强'][level]}
        </span>
    );
}

function ReaderTerms({ open, onClose }) {
    return (
        <Modal open={open} title="读者服务条款" onCancel={onClose} centered
            footer={<Button type="primary" onClick={onClose}>我已阅读</Button>}>
            <p>注册后，你将获得读者账号。请使用自己的用户名和密码登录，妥善保管账号。</p>
            <p>系统会保存你填写的用户名、电话号码和性别。登录后可在个人中心查看个人资料、修改电话或密码。</p>
            <p>借阅、归还和收藏会记录在你的账号下。请按借阅列表中的应还日期归还图书，逾期可能产生罚款并限制借阅。</p>
            <p>登录后的智能问答会保留会话记录，可在历史会话中管理。请勿在公共留言中发布密码或联系方式。</p>
        </Modal>
    );
}

export default function RegisterForm() {
    const [form] = Form.useForm();
    const password = Form.useWatch('password', form);
    const [pending, setPending] = useState(false);
    const [registered, setRegistered] = useState('');
    const [showTerms, setShowTerms] = useState(false);
    const [error, setError] = useState('');
    const request = useRef(null);

    useEffect(() => () => request.current?.abort(), []);

    async function onFinish({ nickname, password, phone, gender }) {
        if (request.current) return;
        request.current = new AbortController();
        const { signal } = request.current;
        setPending(true);
        setError('');
        try {
            const { data } = await axios.post(baseURL + '/register', {
                nickname: nickname.trim(), password, phone: phone.trim(), gender,
            }, { signal, timeout: 15000 });
            if (signal.aborted) return;
            if (data?.ok !== 'true' && data?.ok !== true) throw new Error('注册未完成');
            setRegistered(nickname.trim());
        } catch (exception) {
            if (signal.aborted) return;
            if (exception.response?.status === 401) {
                form.setFields([{ name: 'nickname', errors: ['该用户名已被使用，请换一个用户名'] }]);
                requestAnimationFrame(() => form.getFieldInstance('nickname')?.focus());
            } else {
                setError('注册服务暂时不可用，请稍后重试');
            }
        } finally {
            request.current = null;
            if (!signal.aborted) setPending(false);
        }
    }

    if (registered) {
        return (
            <section className="register-success" aria-labelledby="created-title">
                <CheckCircleFilled aria-hidden="true" />
                <h1 className="auth-title" id="created-title">注册成功</h1>
                <p role="status">读者账号 <strong>{registered}</strong> 已创建。<br />现在可以登录借阅和收藏图书了。</p>
                <Link className="register-next" to="/login" state={{ registeredName: registered }} replace>
                    前往登录
                </Link>
                <p className="auth-alternate"><Link to="/preview/books">先浏览馆藏</Link></p>
            </section>
        );
    }

    return (
        <Form form={form} name="register" layout="vertical" className="registerform"
            requiredMark={false} disabled={pending} onFinish={onFinish} scrollToFirstError>
            <h1 className="auth-title">创建读者账号</h1>
            <Form.Item name="nickname" label="用户名"
                rules={[{ required: true, whitespace: true, message: '请输入用户名' }]}>
                <Input prefix={<UserOutlined aria-hidden="true" />} autoComplete="username" maxLength={30} placeholder="设置登录用户名" />
            </Form.Item>
            <div className="register-password">
                <Form.Item name="password" label="密码" rules={[
                    { required: true, whitespace: true, message: '请设置密码' },
                    { max: 30, message: '密码不能超过 30 个字符' },
                ]}>
                    <Input.Password prefix={<LockOutlined aria-hidden="true" />} autoComplete="new-password" placeholder="建议组合字母、数字和符号" />
                </Form.Item>
                <PasswordStrength password={password} />
            </div>
            <Form.Item name="confirm" label="确认密码" dependencies={['password']} rules={[
                { required: true, message: '请再次输入密码' },
                ({ getFieldValue }) => ({
                    validator(_, value) {
                        return !value || getFieldValue('password') === value
                            ? Promise.resolve() : Promise.reject(new Error('两次输入的密码不一致'));
                    },
                }),
            ]}>
                <Input.Password prefix={<LockOutlined aria-hidden="true" />} autoComplete="new-password" placeholder="再次输入密码" />
            </Form.Item>
            <div className="register-contact">
                <Form.Item name="phone" label="电话号码" rules={[
                    { required: true, whitespace: true, message: '请输入电话号码' },
                    { pattern: /^\+?\d[\d ()-]*\d$/, message: '请检查电话号码格式', transform: value => value?.trim() },
                ]}>
                    <Input type="tel" autoComplete="tel" maxLength={30} placeholder="请输入电话号码" />
                </Form.Item>
                <Form.Item name="gender" label="性别" rules={[{ required: true, message: '请选择性别' }]}>
                    <Select placeholder="请选择" options={['男性', '女性', '其他'].map(value => ({ label: value, value }))} />
                </Form.Item>
            </div>
            <Form.Item className="register-agreement">
                <Form.Item noStyle name="agreement" valuePropName="checked" rules={[
                    { validator: (_, checked) => checked ? Promise.resolve() : Promise.reject(new Error('请阅读并同意读者服务条款')) },
                ]}>
                    <Checkbox>我已阅读并同意</Checkbox>
                </Form.Item>
                <button type="button" onClick={() => setShowTerms(true)}>《读者服务条款》</button>
            </Form.Item>
            <ReaderTerms open={showTerms} onClose={() => setShowTerms(false)} />
            {error && <Alert type="error" showIcon message={error} />}
            <Button className="auth-submit" block loading={pending} type="primary" htmlType="submit">创建账号</Button>
            <p className="auth-alternate">已有账号？ <Link to="/login">去登录</Link></p>
        </Form>
    );
}

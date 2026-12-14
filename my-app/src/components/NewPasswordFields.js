import { LockOutlined } from '@ant-design/icons';
import { Form, Input } from 'antd';
import './NewPasswordFields.css';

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

export default function NewPasswordFields({ label = '密码', checkCurrent = false }) {
    const password = Form.useWatch('password');
    return (
        <>
            <div className="new-password-fields">
                <Form.Item name="password" label={label} dependencies={checkCurrent ? ['currentPassword'] : []} rules={[
                    ({ getFieldValue }) => ({
                        validator: (_, value) => checkCurrent && value && value === getFieldValue('currentPassword')
                            ? Promise.reject(new Error('新密码不能与原密码相同')) : Promise.resolve(),
                    }),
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
        </>
    );
}

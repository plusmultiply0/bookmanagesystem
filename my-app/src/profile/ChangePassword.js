import { LockOutlined } from '@ant-design/icons';
import { Form, Input } from 'antd';
import NewPasswordFields from '../components/NewPasswordFields';
import { updatePassword } from '../api/profile';
import AccountDialog from './AccountDialog';

function describeFailure(error) {
    const status = error.response?.status;
    if (status === 403) return '原密码不正确，请重新输入。';
    if (status === 429) return '尝试次数过多，请稍后再试。';
    if (status === 400) return '请检查原密码和新密码，两者不能相同。';
    return '未能确认修改结果，请检查网络后重试。';
}

export default function ChangePassword({ open, onClose, onSaved }) {
    async function save({ currentPassword, password }) {
        await updatePassword(currentPassword, password);
        onSaved();
    }
    return (
        <AccountDialog name="study-password" title="修改密码" open={open} onClose={onClose}
            submitText="确认修改" onSave={save} failure={describeFailure}>
            <p className="study-password-hint">修改后，其他设备需要重新登录。新密码最多 30 个字符。</p>
            <Form.Item name="currentPassword" label="原密码" rules={[
                { required: true, message: '请输入原密码' },
            ]}>
                <Input.Password autoComplete="current-password" placeholder="输入当前登录密码"
                    prefix={<LockOutlined aria-hidden="true" />} />
            </Form.Item>
            <NewPasswordFields label="新密码" checkCurrent />
        </AccountDialog>
    );
}

import NewPasswordFields from '../components/NewPasswordFields';
import { updatePassword } from '../api/profile';
import AccountDialog from './AccountDialog';

export default function ChangePassword({ username, admin, open, onClose, onSaved }) {
    async function save({ password }) {
        const { data } = await updatePassword(username, password, admin);
        if (!/^ok[!！]?$/i.test(data?.msg)) throw new Error();
        onSaved();
    }
    return (
        <AccountDialog name="study-password" title="修改密码" open={open} onClose={onClose}
            submitText="确认修改" onSave={save} failure="未能确认修改结果，请检查网络后重试。">
            <p className="study-password-hint">建议组合字母、数字和符号，最多 30 个字符。</p>
            <NewPasswordFields label="新密码" />
        </AccountDialog>
    );
}

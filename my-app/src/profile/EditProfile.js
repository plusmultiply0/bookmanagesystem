import { Form, Input } from 'antd';
import { updateProfile } from '../api/profile';
import AccountDialog from './AccountDialog';

export default function EditProfile({ info, open, onClose, onSaved }) {
    async function save(values) {
        const { data } = await updateProfile(info.username, values);
        if (data?.username !== info.username) throw new Error();
        onSaved(data);
    }
    return (
        <AccountDialog name="study-profile" title="编辑个人资料" open={open}
            initialValues={{ tel: info.tel || '', intro: info.intro || '' }} onSave={save} onClose={onClose}
            submitText="保存修改" failure="资料保存失败，输入已保留，请重试。">
            <dl className="study-readonly">
                <div><dt>用户名</dt><dd>{info.username}</dd></div>
                <div><dt>性别</dt><dd>{info.sex || '未填写'}</dd></div>
            </dl>
            <Form.Item name="tel" label="电话号码" rules={[
                { required: true, whitespace: true, message: '请输入电话号码' },
                { pattern: /^\+?\d[\d ()-]*\d$/, transform: value => value?.trim(), message: '请检查电话号码格式' },
                { max: 30, message: '电话号码不能超过 30 个字符' },
            ]}>
                <Input type="tel" autoComplete="tel" maxLength={30} placeholder="请输入电话号码" />
            </Form.Item>
            <Form.Item name="intro" label="个人简介" rules={[{ max: 120, message: '个人简介不能超过 120 字' }]}>
                <Input.TextArea rows={4} showCount maxLength={120} placeholder="写下你喜欢的书或作者…" />
            </Form.Item>
        </AccountDialog>
    );
}

import { useState } from 'react';
import { EyeInvisibleOutlined, EyeOutlined, IdcardOutlined } from '@ant-design/icons';

function Phone({ value }) {
    const [visible, setVisible] = useState(false);
    if (!value) return '未填写';
    const digits = value.replace(/\D/g, '');
    const masked = digits.length >= 8 ? digits.slice(0, 3) + '****' + digits.slice(-4) : '****';
    return (
        <span className="study-phone">
            {visible ? value : masked}
            <button type="button" aria-label={visible ? '隐藏电话号码' : '显示电话号码'}
                aria-pressed={visible} onClick={() => setVisible(!visible)}>
                {visible ? <EyeInvisibleOutlined /> : <EyeOutlined />}
            </button>
        </span>
    );
}

export default function ProfileDetails({ info, children }) {
    return (
        <section className="study-panel">
            <header>
                <h2><IdcardOutlined aria-hidden="true" />个人资料</h2>
                {children}
            </header>
            <dl className="study-details">
                <div><dt>用户名</dt><dd>{info.username}</dd></div>
                <div><dt>性别</dt><dd>{info.sex || '未填写'}</dd></div>
                <div><dt>电话号码</dt><dd><Phone key={info.tel} value={info.tel} /></dd></div>
                <div><dt>个人简介</dt><dd>{info.intro?.trim() || '还没有填写个人简介'}</dd></div>
            </dl>
        </section>
    );
}

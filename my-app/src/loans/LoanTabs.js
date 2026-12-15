import { HistoryOutlined, ReadOutlined, FileTextOutlined } from '@ant-design/icons';
import { NavLink } from 'react-router-dom';

export const sections = {
    borrowList: { title: '我的借阅', icon: ReadOutlined },
    borrowHistory: { title: '借阅历史', icon: HistoryOutlined },
    defaultRecord: { title: '图书违约', icon: FileTextOutlined },
};

export default function LoanTabs() {
    return (
        <nav className="loan-tabs" aria-label="借阅管理">
            {Object.entries(sections).map(([key, { title, icon: Icon }]) => (
                <NavLink to={'/home/' + key} key={key}><Icon aria-hidden="true" />{title}</NavLink>
            ))}
        </nav>
    );
}

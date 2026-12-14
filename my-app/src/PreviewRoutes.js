import { ConfigProvider } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import { Navigate, Routes, Route } from 'react-router-dom';
import LibraryFrame from './components/LibraryFrame';
import { BookPreview } from './beforeLogin';
import { PreviewHotRanking } from './beforeLoginHot';
import './preview/Responsive.css';

const theme = {
    token: {
        colorPrimary: '#185441', colorText: '#163e34', colorBorder: '#d4dbd0',
        borderRadius: 8, fontFamily: '"PingFang SC", "Microsoft YaHei", sans-serif',
    },
};

export default function PreviewRoutes() {
    return (
        <ConfigProvider theme={theme} locale={zhCN}>
            <LibraryFrame className="preview">
                <Routes>
                    <Route path="books" element={<BookPreview />} />
                    <Route path="hotRanking" element={<PreviewHotRanking />} />
                    <Route path="*" element={<Navigate to="/preview/books" replace />} />
                </Routes>
            </LibraryFrame>
        </ConfigProvider>
    );
}

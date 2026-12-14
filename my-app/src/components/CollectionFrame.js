import { ConfigProvider } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import LibraryFrame from './LibraryFrame';

const theme = {
    token: {
        colorPrimary: '#185441', colorText: '#163e34', colorBorder: '#d4dbd0',
        borderRadius: 8, fontFamily: '"PingFang SC", "Microsoft YaHei", sans-serif',
    },
};

export default function CollectionFrame({ header, children }) {
    return (
        <ConfigProvider theme={theme} locale={zhCN}>
            <LibraryFrame className="preview" header={header}>{children}</LibraryFrame>
        </ConfigProvider>
    );
}

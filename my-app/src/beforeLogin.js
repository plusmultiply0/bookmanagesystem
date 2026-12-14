import PreviewHero from './preview/PreviewHero';
import { Button, Modal, Space } from 'antd';
import { ExclamationCircleFilled } from '@ant-design/icons';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Detail } from './bookdata';
import useBookSearch from './hooks/useBookSearch';
import CatalogSearch from './preview/CatalogSearch';
import CatalogResults from './preview/CatalogResults';
import BookQA from './components/BookQA';

function previewActions(book) {
    return [
        <FakeBorrowCollect key="borrow" name="借阅" />,
        <Detail key="detail" data={book} />,
        <FakeBorrowCollect key="collect" name="收藏" />,
    ];
}

function BookPreview() {
    const [params] = useSearchParams();
    const keyword = (params.get('q') || '').trim();
    const requested = params.get('mode');
    const mode = ['semantic', 'hybrid'].includes(requested) ? requested : 'keyword';
    return <Catalog key={params.toString()} initialSearch={{ keyword, mode }} />;
}

function Catalog({ initialSearch }) {
    const search = useBookSearch(initialSearch);
    return (
        <>
            <PreviewHero>
                <CatalogSearch search={search} />
            </PreviewHero>
            <div className="library-width preview-content">
                {search.mode === 'qa'
                    ? <BookQA renderActions={previewActions} />
                    : <CatalogResults key={JSON.stringify([search.mode, search.field, search.keyword])}
                        search={search} renderActions={previewActions} />}
            </div>
        </>
    );
}

const { confirm } = Modal;

const FakeBorrowCollect = (props) => {
    const name = props.name

    const buttontype = name === "收藏" ? 'dashed' :'default'

    const navigate = useNavigate();

    const handleCilck = () => {
        confirm({
            title: '提示',
            icon: <ExclamationCircleFilled />,
            content: '收藏或借阅前请先登录！',
            okText: '去登录',
            cancelText: '取消',
            onOk() {
                navigate('/login')
            },
            onCancel() {

            },
        });
    }

    return (
        <>
            <Space>
                <Button onClick={handleCilck} type={buttontype}>{name}</Button>
            </Space>
        </>
    )
}



export { BookPreview, FakeBorrowCollect };

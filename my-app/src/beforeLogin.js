import PreviewHero from './preview/PreviewHero';
import { Modal } from 'antd';
import { ExclamationCircleFilled, HeartOutlined } from '@ant-design/icons';
import { useNavigate, useSearchParams } from 'react-router-dom';
import BookDetail from './preview/BookDetail';
import useBookSearch from './hooks/useBookSearch';
import CatalogSearch from './preview/CatalogSearch';
import CatalogResults from './preview/CatalogResults';
import BookQA from './components/BookQA';

function previewActions(book) {
    const borrow = <FakeBorrowCollect key="borrow" name="借阅" disabled={book.number === 0} />;
    const collect = <FakeBorrowCollect key="collect" name="收藏" />;
    return [
        borrow,
        <BookDetail key="detail" book={book}>{collect}{borrow}</BookDetail>,
        collect,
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

function FakeBorrowCollect({ name, disabled }) {
    const navigate = useNavigate();
    const collect = name === '收藏';
    function requireLogin() {
        confirm({
            title: '登录后继续',
            icon: <ExclamationCircleFilled />,
            content: '收藏或借阅前请先登录！',
            okText: '去登录',
            cancelText: '取消',
            onOk: () => navigate('/login'),
        });
    }
    return (
        <button type="button" className={collect ? 'save-book' : 'preview-action primary borrow'}
            disabled={disabled} aria-label={name} title={name} onClick={requireLogin}>
            {collect ? <HeartOutlined /> : name}
        </button>
    );
}

export { BookPreview, FakeBorrowCollect };

import { useMemo, useState } from 'react';
import { message } from 'antd';
import { Outlet, useMatch } from 'react-router-dom';
import CollectionFrame from '../components/CollectionFrame';
import { StockContext } from '../hooks/useBookStock';
import BookDetail from '../preview/BookDetail';
import ReaderHeader from './ReaderHeader';
import { useCollections, SaveButton } from './Collections';
import { useLoans, BorrowButton, LoanDialog } from './Loans';
import './ReaderFrame.css';

function StatusError({ label, retry }) {
    return (
        <div role="alert" className="reader-error">
            暂时无法加载{label}，其他功能仍可使用。
            <button onClick={retry}>重新加载{label}</button>
        </div>
    );
}

function ReaderContent({ username }) {
    const [notice, holder] = message.useMessage();
    const [stock, setStock] = useState(new Map());
    const onShelf = Boolean(useMatch('/home/collectList'));
    const collections = useCollections(username, notice, onShelf);
    const loans = useLoans(username, notice, (key, number) =>
        setStock(previous => new Map(previous).set(key, number)));

    function renderActions(book) {
        const borrow = <BorrowButton key="borrow" book={book} loans={loans} />;
        const save = <SaveButton key="save" book={book} collections={collections} />;
        return [
            borrow,
            <BookDetail key="detail" book={book}>{save}{borrow}</BookDetail>,
            save,
        ];
    }

    const personal = useMemo(() => ({
        saved: collections.ready ? collections.saved : null,
        borrowed: loans.ready ? loans.active : null,
    }), [collections.ready, collections.saved, loans.ready, loans.active]);
    const revisions = { borrow: loans.revision, collect: collections.revision };
    return (
        <StockContext.Provider value={stock}>
            {holder}
            {!onShelf && collections.failed && <StatusError label="收藏状态" retry={collections.retry} />}
            {loans.failed && <StatusError label="借阅记录" retry={loans.retry} />}
            <Outlet context={{ renderActions, revisions, username, personal, collections }} />
            <LoanDialog loans={loans} />
        </StockContext.Provider>
    );
}

export default function ReaderFrame() {
    const username = localStorage.getItem('loggedUser');
    return (
        <CollectionFrame header={<ReaderHeader />}>
            <ReaderContent key={username} username={username} />
        </CollectionFrame>
    );
}

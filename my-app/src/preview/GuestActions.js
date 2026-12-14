import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { HeartOutlined, ReadOutlined } from '@ant-design/icons';
import { Modal } from 'antd';
import BookDetail from './BookDetail';
import './GuestActions.css';

export function GuestAction({ name, book }) {
    const [open, setOpen] = useState(null);
    const navigate = useNavigate();
    const collect = name === '收藏';
    const unavailable = !collect && book?.number === 0;
    return (
        <>
            <button type="button" className={collect ? 'save-book' : 'preview-action primary borrow'}
                disabled={unavailable} aria-label={name} title={unavailable ? '暂时无可借馆藏' : name}
                onClick={() => setOpen(true)} aria-haspopup="dialog">
                {collect ? <HeartOutlined /> : name}
            </button>
            {open !== null && <Modal centered open={open} afterClose={() => setOpen(null)} onCancel={() => setOpen(false)}
                wrapClassName="guest-prompt" width={380}
                title={<><ReadOutlined aria-hidden="true" /> 登录后继续{name}</>}
                cancelText="继续浏览" okText="去登录" onOk={() => navigate('/login')}>
                {book?.name && <p>《{book.name}》</p>}
                <p>收藏或借阅前请先登录！</p>
                <Link to="/register">注册读者账号</Link>
            </Modal>}
        </>
    );
}

export function previewActions(book) {
    const borrow = <GuestAction key="borrow" name="借阅" book={book} />;
    const collect = <GuestAction key="collect" name="收藏" book={book} />;
    return [
        borrow,
        <BookDetail key="detail" book={book}>{collect}{borrow}</BookDetail>,
        collect,
    ];
}

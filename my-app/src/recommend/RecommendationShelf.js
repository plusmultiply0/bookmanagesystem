import { ReadOutlined } from '@ant-design/icons';
import { useOutletContext } from 'react-router-dom';
import { getRecommendations } from '../api/profile';
import useReaderList from '../member/useReaderList';
import BookItem from '../preview/BookItem';
import SectionState from '../profile/SectionState';
import './RecommendationShelf.css';

export default function RecommendationShelf({ tags }) {
    const { renderActions } = useOutletContext();
    const { items, failed, retry } = useReaderList(getRecommendations, tags);

    return (
        <section className="taste-shelf" aria-labelledby="shelf-title">
            <header className="taste-heading">
                <h2 id="shelf-title"><ReadOutlined aria-hidden="true" />为你推荐</h2>
            </header>
            {!items && <SectionState title="推荐图书" failed={failed} retry={retry} />}
            {items?.length === 0 && <p>暂无匹配的图书，请稍后再试。</p>}
            <div className="taste-books">
                {items?.map(book => (
                    <BookItem key={book.key} book={book} actions={renderActions(book)} />
                ))}
            </div>
        </section>
    );
}

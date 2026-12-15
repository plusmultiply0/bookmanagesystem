import '../preview/Preview.css';
import './Shelf.css';

export default function ShelfHeader() {
    return (
        <header className="preview-hero shelf-hero">
            <div className="library-width library-copy">
                <h1>我的收藏<span aria-hidden="true">藏書</span></h1>
                <p>从收藏的好书里，挑一本今天读。</p>
            </div>
        </header>
    );
}

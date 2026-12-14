import LibraryFrame from './LibraryFrame';
import landscape from '../images/book-landscape.webp';
import LibrarySearch from './LibrarySearch';
import LibraryShelves from './LibraryShelves';

export default function LandingPage() {
    return (
        <LibraryFrame>
            <section className="library-hero" aria-labelledby="library-title">
                <div className="library-width library-intro">
                    <div className="library-copy">
                        <h1 id="library-title">书中自有山海<span aria-hidden="true">藏書</span></h1>
                        <p>自由探索馆藏，发现下一本心仪好书。</p>
                        <LibrarySearch />
                    </div>
                    <img className="library-art" src={landscape} alt="" width="1536" height="1024" />
                </div>
            </section>
            <LibraryShelves />
            </LibraryFrame>
    );
}

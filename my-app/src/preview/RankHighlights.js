import { CrownFilled } from '@ant-design/icons';
import { BookCover, Availability } from './BookItem';

function Laurel({ position }) {
    return (
        <div className="rank-laurel" aria-label={`第 ${position} 名`}>
            <svg viewBox="0 0 80 48" aria-hidden="true">
                {['translate(0 0)', 'translate(80 0) scale(-1 1)'].map(transform => (
                    <g key={transform} transform={transform} fill="currentColor">
                        <path d="M32 44Q8 36 13 12" stroke="currentColor" fill="none" strokeWidth="1.5" />
                        <path d="M13 17Q8 11 17 5Q18 12 13 17M13 26Q5 25 4 15Q11 18 13 26
                            M14 29Q12 21 20 17Q20 25 14 29M19 36Q9 36 7 28Q16 29 19 36
                            M21 37Q16 30 23 26Q25 31 21 37M29 42Q23 46 15 40Q23 37 29 42
                            M29 41Q24 37 28 31Q33 36 29 41" />
                    </g>
                ))}
            </svg>
            <strong aria-hidden="true">{position}</strong>
        </div>
    );
}

function Heat({ value, maximum }) {
    return (
        <div aria-hidden="true" className="rank-heat">
            <span style={{ width: (100 * value / maximum) + '%' }} />
        </div>
    );
}

function RankHighlights({ books, renderActions, metric, maximum }) {
    return (
        <div className={'podium places-' + books.length}>
            {books.map((book, index) => (
                <article className={'medallist place-' + (index + 1)} key={book.key}>
                    <Laurel position={index + 1} />
                    <div className="medal-book"><BookCover book={book} /></div>
                    <div className="medal-copy">
                        <h2 title={book.name}>{book.name}</h2>
                        <p title={book.author}>{book.author}</p>
                        <Availability number={book.number} />
                        <div className="rank-value">
                            {index === 0 && <CrownFilled aria-hidden="true" />}
                            {metric} <strong>{book.value}</strong> 次
                        </div>
                        <Heat value={book.value} maximum={maximum} />
                    </div>
                    <div className="item-actions">{renderActions(book)}</div>
                </article>
            ))}
        </div>
    );
}

export default function RankedBooks({ books, renderActions, metric }) {
    const maximum = Math.max(1, ...books.map(book => book.value));
    return (
        <>
            <RankHighlights books={books.slice(0, 3)} renderActions={renderActions} metric={metric} maximum={maximum} />
            <ol className="rank-rows" start={4}>
                {books.slice(3).map((book, index) => (
                    <li className="rank-row" key={book.key}>
                        <strong className="rank-number">{String(index + 4).padStart(2, '0')}</strong>
                        <BookCover book={book} />
                        <div className="item-copy">
                            <h3 title={book.name}>{book.name}</h3>
                            <p>{[book.author, book.type].filter(Boolean).join(' · ')}</p>
                        </div>
                        <div className="rank-count">
                            {metric} <strong>{book.value}</strong> 次
                            <Heat value={book.value} maximum={maximum} />
                        </div>
                        <Availability number={book.number} />
                        <div className="item-actions">{renderActions(book)}</div>
                    </li>
                ))}
            </ol>
        </>
    );
}

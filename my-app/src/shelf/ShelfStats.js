import { AppstoreOutlined, ClockCircleOutlined, HeartOutlined, ReadOutlined } from '@ant-design/icons';
import './ShelfStats.css';

export default function ShelfStats({ books }) {
    const stats = [
        ['全部收藏', HeartOutlined, books?.length, '本'],
        ['当前可借', ReadOutlined, books?.filter(book => book.number > 0).length, '本'],
        ['已借完', ClockCircleOutlined, books?.filter(book => book.number != null && book.number <= 0).length, '本'],
        ['图书分类', AppstoreOutlined, books && new Set(books.map(book => book.type?.trim()).filter(Boolean)).size, '类'],
    ];
    return (
        <dl className="shelf-stats" aria-label="收藏概览">
            {stats.map(([label, Icon, count, unit]) => (
                <div key={label}>
                    <dt><Icon aria-hidden="true" />{label}</dt>
                    <dd><strong>{count ?? '—'}</strong>{unit}</dd>
                </div>
            ))}
        </dl>
    );
}

import { sections } from './LoanTabs';
import './LoanBanner.css';

const banners = {
    borrowList: ['借閱', '书有归期，阅读无界。'],
    borrowHistory: ['書跡', '翻过的每一页，都是阅读的足迹。'],
    defaultRecord: ['守約', '核对逾期明细，及时归还图书。'],
};

export default function LoanBanner({ page }) {
    const [stamp, subtitle] = banners[page];
    return (
        <header className={'preview-hero loan-banner ' + page}>
            <div className="library-width library-copy">
                <h1>{sections[page].title}<span aria-hidden="true">{stamp}</span></h1>
                <p>{subtitle}</p>
            </div>
        </header>
    );
}

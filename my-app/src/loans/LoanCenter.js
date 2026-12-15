import CollectionFrame from '../components/CollectionFrame';
import ReaderHeader from '../member/ReaderHeader';
import { BorrowList, BorrowHistory } from '../borrow';
import { DefaultRecord } from '../defaultrecord';
import LoanBanner from './LoanBanner';
import LoanTabs from './LoanTabs';
import '../preview/Preview.css';
import './LoanCenter.css';
import './Responsive.css';

const views = { borrowList: BorrowList, borrowHistory: BorrowHistory, defaultRecord: DefaultRecord };

export default function LoanCenter({ page }) {
    const View = views[page];
    return (
        <CollectionFrame header={<ReaderHeader inLoans />}>
            <LoanBanner page={page} />
            <div className="library-width loan-center">
                <LoanTabs />
                <View key={page} username={localStorage.getItem('loggedUser')} />
            </div>
        </CollectionFrame>
    );
}

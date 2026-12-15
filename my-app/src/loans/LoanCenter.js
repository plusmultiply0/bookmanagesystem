import CollectionFrame from '../components/CollectionFrame';
import ReaderHeader from '../member/ReaderHeader';
import { BorrowList, BorrowHistory } from '../borrow';
import { DefaultRecord } from '../defaultrecord';
import '../preview/Preview.css';

const views = { borrowList: BorrowList, borrowHistory: BorrowHistory, defaultRecord: DefaultRecord };

export default function LoanCenter({ page }) {
    const View = views[page];
    return (
        <CollectionFrame header={<ReaderHeader inLoans />}>
            <div className="library-width preview-content">
                <View />
            </div>
        </CollectionFrame>
    );
}

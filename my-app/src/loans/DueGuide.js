import { BellOutlined } from '@ant-design/icons';
import './DueGuide.css';

export default function DueGuide({ records, ledger }) {
    const active = records.filter(row => row.state.count && row.state.left != null);
    const urgent = active.filter(row => row.state.left >= 0 && row.state.left <= 3)
        .sort((a, b) => a.state.left - b.state.left);
    const first = urgent[0];
    if (!first) return null;
    const copies = urgent.reduce((n, row) => n + row.state.count, 0);
    return (
        <section className="due-guide" aria-label="近期应还">
            <div className="due-note">
                <BellOutlined aria-hidden="true" />
                <span>《{first.name}》{first.state.left ? first.state.left + ' 天后到期' : '今天应还'}，3 天内共需归还 {copies} 册</span>
                <button type="button" onClick={() => ledger.show({ status: 'soon', order: 'due' })}>查看临期 →</button>
            </div>
        </section>
    );
}

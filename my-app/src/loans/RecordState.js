import { Link } from 'react-router-dom';
import { ReadOutlined, ReloadOutlined, SafetyCertificateOutlined } from '@ant-design/icons';
import './RecordState.css';

const labels = {
    loans: ['在借书目', '暂无在借图书', '去馆藏挑一本想读的书吧。'],
    history: ['借阅历史', '还没有借阅记录', '借阅后，可以在这里回看每段阅读经历。'],
    fees: ['违约记录', '暂无图书违约记录', '当前暂无超期费用。请按“我的借阅”中的应还日期归还图书。'],
};

export default function RecordState({ source, page, size, clear, incomplete, children }) {
    if (size > 0) return children;
    const [label, empty, hint] = labels[page];
    if (source.failed) {
        return (
            <div className="record-state" role="alert">
                <h2>暂时无法加载{label}</h2>
                <p>请检查网络连接后再试。</p>
                <button className="preview-action" onClick={source.retry}><ReloadOutlined />重新加载</button>
            </div>
        );
    }
    if (!source.items) {
        return (
            <div className="record-loading" role="status">
                正在加载{label}…
                <div aria-hidden="true" /><div aria-hidden="true" />
            </div>
        );
    }
    const Icon = page === 'fees' ? SafetyCertificateOutlined : ReadOutlined;
    return (
        <div className="record-state" role="status">
            <Icon aria-hidden="true" />
            {clear ? <>
                <h2>没有符合筛选条件的记录</h2>
                <button className="preview-action" onClick={clear}>查看全部</button>
            </> : <>
                <h2>{incomplete ? '暂时无法确认违约情况' : empty}</h2>
                {!incomplete && <p>{hint}</p>}
                {page === 'fees' && <Link className="preview-action" to="/home/borrowList">我的借阅</Link>}
                <Link className="preview-action primary" to="/home/bookList">浏览馆藏</Link>
            </>}
        </div>
    );
}

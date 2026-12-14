import { ReadOutlined, ReloadOutlined } from '@ant-design/icons';
import './ResultState.css';

export default function ResultState({ loading, ranking, message, retry, clear }) {
    if (loading) {
        return (
            <div role="status" className="preview-loading">
                <p>{message}</p>
                <div aria-hidden="true" className={ranking ? 'loading-books ranking-loading' : 'loading-books'}>
                    {Array.from({ length: ranking ? 3 : 5 }, (_, index) => <div key={index} />)}
                </div>
            </div>
        );
    }
    return (
        <div className="preview-status" role={retry ? 'alert' : 'status'}>
            <ReadOutlined aria-hidden="true" />
            <p>{message}</p>
            {retry && <button className="preview-action" onClick={retry}><ReloadOutlined />重试</button>}
            {clear && <button className="preview-action" onClick={clear}>重置筛选</button>}
        </div>
    );
}

import { Skeleton } from 'antd';

export default function SectionState({ title, failed, retry }) {
    if (!failed) {
        return <div role="status" aria-label={'正在加载' + title}>
            <Skeleton title={false} paragraph={{ rows: 2 }} />
        </div>;
    }
    return (
        <div role="alert" className="study-empty">
            暂时无法加载{title}
            <button className="study-link" onClick={retry}>重新加载{title}</button>
        </div>
    );
}

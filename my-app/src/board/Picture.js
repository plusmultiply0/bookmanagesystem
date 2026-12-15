import { useState } from 'react';
import { Image } from 'antd';
import { PictureOutlined, ReloadOutlined, ZoomInOutlined } from '@ant-design/icons';
import { baseURL } from '../api/base';
import './Picture.css';

export default function Picture({ filename }) {
    const [attempt, setAttempt] = useState(0);
    const [failed, setFailed] = useState(false);
    const [visible, setVisible] = useState(false);
    if (failed) return (
        <div className="board-picture-error">
            <PictureOutlined aria-hidden="true" />图片暂时无法显示
            <button onClick={() => { setAttempt(n => n + 1); setFailed(false); }}>
                <ReloadOutlined aria-hidden="true" />重新加载图片
            </button>
        </div>
    );
    return (
        <button className="board-picture" aria-label="查看留言大图" aria-haspopup="dialog"
            onClick={event => { if (event.currentTarget.contains(event.target)) setVisible(true); }}>
            <Image loading="lazy" alt="留言配图" onError={() => setFailed(true)}
                src={baseURL + '/mbimages/' + encodeURIComponent(filename) + (attempt ? '?retry=' + attempt : '')}
                preview={{ visible, onVisibleChange: setVisible, mask: <ZoomInOutlined /> }} />
        </button>
    );
}

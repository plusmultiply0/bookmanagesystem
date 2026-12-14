import { useEffect, useRef, useState } from 'react';
import SliderCaptcha from 'rc-slider-captcha';
import createPuzzle from 'create-puzzle';
import picture from '../images/captcha2.jpg';
import './LoginPuzzle.css';

export default function LoginPuzzle({ onVerified }) {
    const container = useRef(null);
    const offset = useRef(null);
    const [width, setWidth] = useState(0);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
        const element = container.current;
        const measure = () => setWidth(element.clientWidth || 250);
        measure();
        if (!window.ResizeObserver) return;
        const observer = new ResizeObserver(measure);
        observer.observe(element);
        return () => observer.disconnect();
    }, []);

    async function request() {
        offset.current = null;
        try {
            const { bgUrl, puzzleUrl, x } = await createPuzzle(picture);
            offset.current = x;
            return { bgUrl, puzzleUrl };
        } catch {
            setFailed(true);
            return {};
        }
    }

    // 拼图源图为 250 × 110，画面和拼图块使用相同缩放比例。
    const scale = width / 250;
    async function verify({ x }) {
        if (!Number.isFinite(x) || !Number.isFinite(offset.current) || Math.abs(x / scale - offset.current) > 5) {
            throw new Error('请对齐拼图');
        }
        onVerified();
    }

    return (
        <div ref={container} className="login-puzzle">
            {failed ? (
                <button type="button" onClick={() => setFailed(false)}>验证图片加载失败，点击重试</button>
            ) : (
                width > 0 && <SliderCaptcha
                    // 组件仅在挂载时绑定拖动事件，宽度改变后需同步更新事件中的坐标系。
                    key={width}
                    mode="float"
                    limitErrorCount={3}
                    request={request}
                    onVerify={verify}
                    bgSize={{ width, height: 110 * scale }}
                    puzzleSize={{ width: 60 * scale, height: 110 * scale }}
                    tipText={{ default: '向右拖动滑块完成拼图', loading: '正在加载拼图…' }}
                />
            )}
        </div>
    );
}

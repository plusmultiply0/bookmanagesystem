import { DoubleRightOutlined } from '@ant-design/icons';
import { useEffect, useRef, useState } from 'react';
import './PuzzleSlider.css';

export default function PuzzleSlider({ puzzle, disabled, onSubmit, onImageError }) {
    const { background, piece, width, height, size, y } = puzzle;
    const [x, setX] = useState(0);
    const grip = useRef(null);
    const slider = useRef(null);
    const maximum = width - size;
    const clamp = value => Math.max(0, Math.min(maximum, Math.round(value)));

    // 首次打开、主动换图和答错重试后，方向键都可以直接操作新题。
    useEffect(() => {
        const frame = window.requestAnimationFrame(() => slider.current?.focus({ preventScroll: true }));
        return () => window.cancelAnimationFrame(frame);
    }, []);

    function handleKey(event) {
        if (disabled) return;
        const step = event.shiftKey ? 32 : 8;
        const positions = {
            ArrowRight: x + step, ArrowUp: x + step,
            ArrowLeft: x - step, ArrowDown: x - step, Home: 0, End: maximum,
        };
        if (Object.hasOwn(positions, event.key)) {
            event.preventDefault();
            setX(clamp(positions[event.key]));
        } else if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            if (!event.repeat && x > 0) onSubmit(x);
        }
    }

    function tapScene(event) {
        if (disabled || grip.current !== null) return;
        const scene = event.currentTarget.getBoundingClientRect();
        // 横向对齐缺口主体的中心（不含右侧凸榫）。
        const next = clamp((event.clientX - scene.left) * width / scene.width - size * .43);
        setX(next);
        if (next > 0) onSubmit(next);
    }

    function dragStart(event) {
        if (disabled || !event.isPrimary || event.button !== 0) return;
        const thumb = event.currentTarget;
        thumb.setPointerCapture(event.pointerId);
        grip.current = event.clientX - thumb.getBoundingClientRect().left;
    }

    // 用原图像素记录位置，窗口尺寸变化后仍能与缺口对齐。
    function move(event, release) {
        const thumb = event.currentTarget;
        if (disabled || grip.current === null || !thumb.hasPointerCapture(event.pointerId)) return;
        const track = thumb.parentElement.getBoundingClientRect();
        const offset = Math.round((event.clientX - track.left - grip.current) * width / track.width);
        const next = clamp(offset);
        setX(next);
        if (release) {
            grip.current = null;
            if (next > 0) onSubmit(next);
        }
    }

    return (
        <div className="puzzle-slider" style={{
            '--left': (100 * x / width) + '%',
            '--piece': (100 * size / width) + '%',
        }}>
            <div className="puzzle-scene" style={{ aspectRatio: width + ' / ' + height }}
                onClick={tapScene} aria-hidden="true">
                <img alt="山水书院拼图" src={background} onError={onImageError} draggable={false} />
                <img className="puzzle-piece" alt="" src={piece} draggable={false}
                    style={{ top: (100 * y / height) + '%' }} onError={onImageError} />
            </div>
            <div className="puzzle-track">
                {!x && '向右滑动，完成拼图'}
                <div className="puzzle-thumb" ref={slider} role="slider" aria-label="移动拼图"
                    aria-valuemin={0} aria-valuemax={maximum} aria-valuenow={x}
                    aria-disabled={disabled} tabIndex={disabled ? -1 : 0}
                    aria-describedby="puzzle-instructions" onKeyDown={handleKey}
                    onPointerDown={dragStart}
                    onPointerMove={event => move(event, false)}
                    onPointerUp={event => move(event, true)}
                    onLostPointerCapture={() => {
                        if (grip.current !== null) setX(0);
                        grip.current = null;
                    }}
                >
                    <DoubleRightOutlined aria-hidden="true" />
                </div>
            </div>
        </div>
    );
}

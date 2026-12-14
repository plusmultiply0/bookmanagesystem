import { DoubleRightOutlined } from '@ant-design/icons';
import { useRef, useState } from 'react';
import './PuzzleSlider.css';

export default function PuzzleSlider({ puzzle, disabled, onSubmit, onImageError }) {
    const { background, piece, width, height, size, y } = puzzle;
    const [x, setX] = useState(0);
    const grip = useRef(null);
    const maximum = width - size;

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
        const next = Math.max(0, Math.min(maximum, offset));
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
            <div className="puzzle-scene" style={{ aspectRatio: width + ' / ' + height }}>
                <img alt="山水书院拼图" src={background} onError={onImageError} draggable={false} />
                <img className="puzzle-piece" alt="" src={piece} draggable={false}
                    style={{ top: (100 * y / height) + '%' }} onError={onImageError} />
            </div>
            <div className="puzzle-track">
                {!x && '向右滑动，完成拼图'}
                <div className="puzzle-thumb" role="slider" aria-label="移动拼图"
                    aria-valuemin={0} aria-valuemax={maximum} aria-valuenow={x}
                    aria-disabled={disabled} tabIndex={disabled ? -1 : 0}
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

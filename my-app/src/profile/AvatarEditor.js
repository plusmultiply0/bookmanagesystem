import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Modal } from 'antd';
import { PictureOutlined } from '@ant-design/icons';
import { updateAvatar } from '../api/profile';
import useDialogEscape from './useDialogEscape';
import './AvatarEditor.css';

const size = 256;

function draw(canvas, image, crop) {
    const side = Math.min(image.width, image.height) / crop.zoom;
    const left = (image.width - side) * crop.x / 100;
    const top = (image.height - side) * crop.y / 100;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fffefa';
    ctx.fillRect(0, 0, size, size);
    ctx.drawImage(image, left, top, side, side, 0, 0, size, size);
}

const center = { zoom: 1, x: 50, y: 50 };

export default function AvatarEditor({ avatar, username, onClose, onSaved }) {
    const [image, setImage] = useState(null);
    const [crop, setCrop] = useState(center);
    const [error, setError] = useState('');
    const [busy, setBusy] = useState(false);
    const [reset, setReset] = useState(false);
    const [reading, setReading] = useState(false);
    const canvas = useRef(null);
    const fileInput = useRef(null);
    const submitting = useRef(false);

    useDialogEscape(true, submitting, onClose);
    useEffect(() => {
        if (image) draw(canvas.current, image, crop);
    }, [image, crop]);

    async function choose(event) {
        const file = event.target.files[0];
        if (!file) return;
        event.target.value = '';
        setError('');
        setReset(false);
        setImage(null);
        if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 5 * 1024 * 1024) {
            setError('请使用 5 MB 以内的 JPG、PNG 或 WebP 图片。');
            return;
        }
        setReading(true);
        const url = URL.createObjectURL(file);
        try {
            const photo = new Image();
            photo.src = url;
            await photo.decode();
            if (!photo.width || !photo.height) throw new Error();
            setCrop(center);
            setImage(photo);
        } catch {
            setError('无法读取这张图片，请重新选择。');
        } finally {
            URL.revokeObjectURL(url);
            setReading(false);
        }
    }

    async function save() {
        if (submitting.current || (!reset && !image)) return;
        submitting.current = true;
        setBusy(true);
        setError('');
        try {
            const blob = reset ? null : await new Promise(resolve =>
                canvas.current.toBlob(resolve, 'image/jpeg', 0.92));
            if (!reset && !blob) throw new Error();
            const { data } = await updateAvatar(blob);
            if (reset ? data?.avatar !== null : !data?.avatar?.startsWith('data:image/jpeg;base64,')) throw new Error();
            onSaved(data.avatar);
        } catch {
            setError('头像保存失败，请重试。');
        } finally {
            submitting.current = false;
            setBusy(false);
        }
    }

    return (
        <Modal centered open title="更换头像" width={440} wrapClassName="study-dialog"
            okText={reset ? '确认恢复' : '保存头像'} onOk={save} confirmLoading={busy}
            okButtonProps={{ disabled: reading || (!image && !reset) }}
            cancelText="取消" cancelButtonProps={{ disabled: busy }} keyboard={false}
            closable={!busy} maskClosable={!busy} onCancel={onClose}>
            <div className="avatar-workshop">
                <div className="avatar-preview">
                    {image ? <canvas width={size} height={size} ref={canvas} aria-label="裁剪预览" /> :
                        avatar && !reset ? <img src={avatar} alt="当前头像" /> : Array.from(username)[0]}
                </div>
                <input type="file" hidden accept="image/jpeg,image/png,image/webp" ref={fileInput} onChange={choose} />
                <div>
                    <Button icon={<PictureOutlined />} disabled={busy} loading={reading}
                        onClick={() => fileInput.current.click()}>选择图片</Button>
                    {avatar && !reset && <Button type="link" disabled={busy || reading} onClick={() => {
                        setImage(null);
                        setError('');
                        setReset(true);
                    }}>恢复默认头像</Button>}
                </div>
                {image ? <fieldset disabled={busy}>
                    {Object.entries({ zoom: '缩放', x: '水平位置', y: '垂直位置' }).map(([key, label]) => (
                        <label key={key}>{label}
                            <input type="range" min={key === 'zoom' ? 1 : 0} max={key === 'zoom' ? 3 : 100}
                                step={key === 'zoom' ? .05 : 1} value={crop[key]}
                                onChange={event => setCrop({ ...crop, [key]: Number(event.target.value) })} />
                        </label>
                    ))}
                </fieldset> : <p>{reset ? '将恢复为用户名首字头像。' : '支持 JPG、PNG、WebP，文件不超过 5 MB。'}</p>}
                {error && <Alert type="error" showIcon message={error} />}
            </div>
        </Modal>
    );
}

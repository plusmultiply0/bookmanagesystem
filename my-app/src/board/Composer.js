import { useEffect, useRef, useState } from 'react';
import { CloseOutlined, PictureOutlined, SendOutlined } from '@ant-design/icons';
import EmojiPicker from './EmojiPicker';
import { memberApi } from '../api/session';
import Monogram from './Monogram';
import './Composer.css';

const limit = 100;
function Attachment({ file, onRemove, disabled }) {
    const [url, setUrl] = useState();
    useEffect(() => {
        const source = URL.createObjectURL(file);
        setUrl(source);
        return () => URL.revokeObjectURL(source);
    }, [file]);
    return (
        <div className="board-attachment">
            <img alt="待发布图片" src={url} />
            <button type="button" aria-label="移除图片" disabled={disabled} onClick={onRemove}>
                <CloseOutlined />
            </button>
        </div>
    );
}

// 兼容原留言接口。编辑时只显示正文，图片在发布时才上传。
async function uploadImage(file, onProgress) {
    const body = new FormData();
    body.append('file', file);
    const { data } = await memberApi.post('/mbuploadimages', body, {
        onUploadProgress: ({ loaded, total }) => {
            if (total) onProgress(Math.min(99, Math.round(loaded * 100 / total)));
        },
    });
    if (!data?.success) throw new Error();
    return '[img]' + file.name + '[/img]';
}

export default function Composer({ username, parent, onPublished, onCancel }) {
    const draftKey = JSON.stringify(['board-draft', localStorage.getItem('admin') === 'true', username, parent?.id]);
    const [text, setText] = useState(() => {
        try { return sessionStorage.getItem(draftKey) || ''; }
        catch { return ''; }
    });
    const sending = useRef(false);
    function edit(value) {
        setText(value);
        try {
            if (value) sessionStorage.setItem(draftKey, value);
            else sessionStorage.removeItem(draftKey);
        } catch {
            // 禁用浏览器存储时，仍可在本页编辑和重试。
        }
    }
    const [image, setImage] = useState(null);
    const [progress, setProgress] = useState(null);
    const [uploadFailed, setUploadFailed] = useState(false);
    const [uploaded, setUploaded] = useState('');
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const editor = useRef(null);
    const picker = useRef(null);
    const label = parent ? '回复' + parent.fromId : '写留言';

    function replaceImage(file) {
        setImage(file);
        setUploaded('');
        setUploadFailed(false);
        setProgress(null);
        setError('');
    }

    function chooseImage(event) {
        const file = event.target.files[0];
        if (!file) return;
        event.target.value = '';
        const ext = { 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp', 'image/gif': 'gif' }[file.type];
        if (!ext) return setError('请选择 JPG、PNG、WebP 或 GIF 格式的图片。');
        setError('');
        // 旧上传接口按文件名保存，避免同名图片互相覆盖。
        const id = crypto.getRandomValues(new Uint32Array(4)).join('-');
        replaceImage(new File([file], id + '.' + ext, { type: file.type }));
    }

    async function submit(event) {
        event.preventDefault();
        if (sending.current || (!text.trim() && !image) || text.length > limit) return;
        sending.current = true;
        setBusy(true);
        setError('');
        setUploadFailed(false);
        let attachment = uploaded;
        try {
            if (image && !attachment) {
                setProgress(0);
                attachment = await uploadImage(image, setProgress);
                setUploaded(attachment);
                setProgress(null);
            }
            await memberApi.post('/addmbcomment', {
                fromId: username, content: text.trim() + attachment, createTime: Date.now(),
                ...(parent ? { type: 'child', commentId: parent.id } : { type: 'parent', likeNum: 0, settop: 0 }),
            });
        } catch (error) {
            if (error.response?.status === 401) return;
            const failedImage = Boolean(image && !attachment);
            setUploadFailed(failedImage);
            setProgress(null);
            if (error.response?.status === 403) setError('登录账号已变化，请刷新后再发布。');
            else setError(failedImage ? '图片上传失败，请重试或移除图片。' : '发布失败，已保留内容，请稍后重试。');
            return;
        } finally {
            sending.current = false;
            setBusy(false);
        }
        edit('');
        replaceImage(null);
        onPublished();
    }

    return (
        <form className={parent ? 'board-editor is-reply' : 'board-editor board-panel'}
            aria-label={label} aria-busy={busy} onSubmit={submit}>
            {!parent && <div className="board-writer"><Monogram name={username} />
                <h2><label htmlFor="board-draft">写留言</label></h2>
            </div>}
            <textarea ref={editor} id={parent ? undefined : 'board-draft'} aria-label={label} maxLength={limit}
                rows={parent ? 2 : 3} autoFocus={Boolean(parent)} disabled={busy} value={text}
                placeholder={parent ? '回复 ' + parent.fromId + '…' : '最近想读哪本书？写下书名、作者，或分享你的想法…'}
                onChange={event => edit(event.target.value)} />
            {image && <Attachment file={image} disabled={busy} onRemove={() => replaceImage(null)} />}
            {progress !== null && <div role="status" className="board-progress">
                <progress value={progress} max="100" aria-label="图片上传进度" />正在上传 {progress}%
            </div>}
            {error && <p role="alert">{error}</p>}
            <div className="board-tools">
                <EmojiPicker editor={editor} text={text} onChange={edit} disabled={busy} />
                {!parent && <>
                    <input ref={picker} type="file" hidden aria-label="选择留言图片"
                        accept="image/png,image/jpeg,image/webp,image/gif" onChange={chooseImage} />
                    <button className="board-tool" type="button" disabled={busy} onClick={() => picker.current.click()}>
                        <PictureOutlined aria-hidden="true" />图片
                    </button>
                </>}
                <span className="board-count">{text.length} / {limit}</span>
                {parent && <button type="button" className="board-tool" onClick={onCancel} disabled={busy}>取消</button>}
                <button className="preview-action primary" type="submit" disabled={busy || (!text.trim() && !image) || text.length > limit}>
                    <SendOutlined aria-hidden="true" />{busy ? '发布中…' : uploadFailed ? '重试发布' : parent ? '发布回复' : '发布留言'}
                </button>
            </div>
        </form>
    );
}

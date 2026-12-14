import { useRef, useState } from 'react';
import { DeleteOutlined } from '@ant-design/icons';
import { Alert, Modal } from 'antd';
import useDialogEscape from './useDialogEscape';
import { clearMottos } from '../api/profile';

export default function ClearMottos({ username, count, onCleared }) {
    const [open, setOpen] = useState(false);
    const [busy, setBusy] = useState(false);
    const [failed, setFailed] = useState(false);
    const submitting = useRef(false);

    useDialogEscape(open, submitting, () => setOpen(false));

    async function clear() {
        if (submitting.current) return;
        submitting.current = true;
        setBusy(true);
        setFailed(false);
        try {
            const { data } = await clearMottos(username);
            if (!/^ok[!！]?$/i.test(data?.msg)) throw new Error();
            setOpen(false);
            onCleared();
        } catch {
            setFailed(true);
        } finally {
            submitting.current = false;
            setBusy(false);
        }
    }

    if (!count) return null;
    return (
        <>
            <button className="study-link clear-mottos" type="button" aria-haspopup="dialog"
                onClick={() => { setFailed(false); setOpen(true); }}>
                <DeleteOutlined aria-hidden="true" />全部删除
            </button>
            <Modal centered open={open} width={400} wrapClassName="study-dialog" title="清空个人座右铭？"
                okText="确认清空" okButtonProps={{ danger: true }} onOk={clear} confirmLoading={busy}
                cancelText="取消" cancelButtonProps={{ disabled: busy }} closable={!busy}
                maskClosable={!busy} keyboard={false} onCancel={() => setOpen(false)}>
                <p>将永久删除你的全部 {count} 条座右铭。删除后无法恢复。</p>
                {failed && <Alert showIcon type="error" message="清空失败，请重试。" />}
            </Modal>
        </>
    );
}

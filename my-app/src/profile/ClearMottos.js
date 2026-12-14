import { useRef, useState } from 'react';
import { DeleteOutlined } from '@ant-design/icons';
import { Alert, Modal } from 'antd';
import useDialogEscape from './useDialogEscape';
import { clearMottos, deleteMotto } from '../api/profile';

export default function ClearMottos({ username, count, idea, onCleared }) {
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
            const { data } = await (idea ? deleteMotto(idea.id) : clearMottos(username));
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

    if (!count && !idea) return null;
    return (
        <>
            <button className={idea ? 'delete-motto' : 'study-link clear-mottos'} type="button"
                aria-label={idea ? '删除座右铭「' + idea.text + '」' : undefined} aria-haspopup="dialog"
                onClick={() => { setFailed(false); setOpen(true); }}>
                <DeleteOutlined aria-hidden="true" />{!idea && '全部删除'}
            </button>
            <Modal centered open={open} width={400} wrapClassName="study-dialog" title={idea ? "删除这条座右铭？" : "清空个人座右铭？"}
                okText={idea ? "确认删除" : "确认清空"} okButtonProps={{ danger: true }} onOk={clear} confirmLoading={busy}
                cancelText="取消" cancelButtonProps={{ disabled: busy }} closable={!busy}
                maskClosable={!busy} keyboard={false} onCancel={() => setOpen(false)}>
                {idea ? <p className="motto-confirm">{idea.text}</p> :
                    <p>将永久删除你的全部 {count} 条座右铭。删除后无法恢复。</p>}
                {failed && <Alert showIcon type="error" message={idea ? "删除失败，请重试。" : "清空失败，请重试。"} />}
            </Modal>
        </>
    );
}

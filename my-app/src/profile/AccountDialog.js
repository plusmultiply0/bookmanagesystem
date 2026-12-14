import { useRef, useState } from 'react';
import { Alert, Form, Modal } from 'antd';
import useDialogEscape from './useDialogEscape';
import './AccountDialog.css';

export default function AccountDialog({ name, title, open, onClose, onSave, initialValues,
    submitText, failure, children }) {
    const [busy, setBusy] = useState(false);
    const [failed, setFailed] = useState(false);
    const submitting = useRef(false);

    useDialogEscape(open, submitting, onClose);

    async function submit(values) {
        if (submitting.current) return;
        submitting.current = true;
        setFailed(false);
        setBusy(true);
        try {
            await onSave(values);
            onClose();
        } catch (error) {
            setFailed(typeof failure === 'function' ? failure(error) : failure);
        } finally {
            submitting.current = false;
            setBusy(false);
        }
    }

    return (
        <Modal centered destroyOnClose open={open} width={470} title={title} wrapClassName="study-dialog"
            onCancel={() => { if (!submitting.current) onClose(); }}
            afterClose={() => setFailed(false)} keyboard={false} maskClosable={!busy} closable={!busy}
            confirmLoading={busy} okText={submitText} okButtonProps={{ htmlType: 'submit', form: name }}
            cancelText="取消" cancelButtonProps={{ disabled: busy }}>
            <Form id={name} name={name} layout="vertical" requiredMark={false} preserve={false}
                disabled={busy} onFinish={submit} initialValues={initialValues}>
                {children}
                {failed && <Alert type="error" showIcon message={failed} />}
            </Form>
        </Modal>
    );
}

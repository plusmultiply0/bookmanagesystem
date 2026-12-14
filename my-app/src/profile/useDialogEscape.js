import { useEffect } from 'react';

// 弹窗进入动画期间焦点还在触发按钮上，也要允许取消。输入法选字和提交中除外。
export default function useDialogEscape(open, submitting, onCancel) {
    useEffect(() => {
        if (!open) return;
        function escape(event) {
            if (event.key !== 'Escape' || event.isComposing || submitting.current) return;
            event.stopPropagation();
            onCancel();
        }
        document.addEventListener('keydown', escape, true);
        return () => document.removeEventListener('keydown', escape, true);
    }, [open, submitting, onCancel]);
}

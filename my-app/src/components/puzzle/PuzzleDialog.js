import { CloseOutlined, ReloadOutlined, SafetyCertificateOutlined } from '@ant-design/icons';
import { Modal } from 'antd';
import './PuzzleDialog.css';

export default function PuzzleDialog({ open, onCancel, onRefresh, busy, children }) {
    return (
        <Modal
            open={open}
            wrapClassName="puzzle-dialog"
            title={<><SafetyCertificateOutlined aria-hidden="true" />安全验证</>}
            width={456}
            centered
            closable={false}
            destroyOnClose
            maskStyle={{ background: 'rgba(14, 39, 33, .42)', backdropFilter: 'blur(5px)' }}
            onCancel={onCancel}
            footer={null}
        >
            <div className="puzzle-actions">
                <button type="button" onClick={onRefresh} disabled={busy}>
                    <ReloadOutlined aria-hidden="true" />换一张
                </button>
                <button type="button" aria-label="关闭验证" onClick={onCancel}>
                    <CloseOutlined aria-hidden="true" />
                </button>
            </div>
            {children}
        </Modal>
    );
}

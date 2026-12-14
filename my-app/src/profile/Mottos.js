import { useRef, useState } from 'react';
import { FormOutlined, PlusOutlined } from '@ant-design/icons';
import { Input } from 'antd';
import { addMotto, getMottos } from '../api/profile';
import useReaderList from '../member/useReaderList';
import SectionState from './SectionState';
import ClearMottos from './ClearMottos';
import './Mottos.css';

export default function Mottos({ username, notice }) {
    const { items, setItems, failed, retry } = useReaderList(getMottos, username);
    const [draft, setDraft] = useState('');
    const [writing, setWriting] = useState(false);
    const [saving, setSaving] = useState(false);
    const pending = useRef(false);

    async function submit(event) {
        event.preventDefault();
        const text = draft.trim();
        if (!text || pending.current || draft.length > 100) return;
        pending.current = true;
        setSaving(true);
        try {
            const { data } = await addMotto(username, text);
            if (!/^ok[!！]?$/i.test(data?.msg)) throw new Error();
            setItems(current => [...current, { id: data.id, username, text }]);
            setDraft('');
            setWriting(false);
            notice.success('已添加座右铭');
        } catch {
            notice.error('添加失败，内容已保留，请重试');
        } finally {
            pending.current = false;
            setSaving(false);
        }
    }

    return (
        <section className="study-panel study-mottos">
            <header>
                <h2><FormOutlined aria-hidden="true" />个人座右铭</h2>
                {items && !writing && <button type="button" className="study-link" onClick={() => setWriting(true)}>
                    <PlusOutlined aria-hidden="true" />添加座右铭
                </button>}
            </header>
            {!items && <SectionState title="座右铭" failed={failed} retry={retry} />}
            {writing && <form onSubmit={submit}>
                <Input.TextArea autoFocus disabled={saving} value={draft} maxLength={100} rows={3}
                    aria-label="座右铭内容" placeholder="写下一句激励自己的话…"
                    onChange={event => setDraft(event.target.value)} />
                <div>
                    <output>{draft.length} / 100</output>
                    <button type="button" disabled={saving} onClick={() => { setDraft(''); setWriting(false); }}>取消</button>
                    <button type="submit" className="preview-action primary" disabled={saving || !draft.trim()}>
                        {saving ? '正在保存…' : '保存座右铭'}
                    </button>
                </div>
            </form>}
            {items && !items.length && !writing && <p className="study-empty">写下喜欢的句子，作为自己的阅读寄语。</p>}
            {items && <ul>{[...items].reverse().map(({ id, text }) =>
                <li key={id}>{text}
                    {!writing && id && <ClearMottos idea={{ id, text }} onCleared={() => {
                        setItems(list => list.filter(item => item.id !== id));
                        notice.success('已删除这条座右铭');
                    }} />}
                </li>)}</ul>}
            {!writing && <ClearMottos count={items?.length} username={username} onCleared={() => {
                setItems([]);
                notice.success('座右铭已清空');
            }} />}
        </section>
    );
}

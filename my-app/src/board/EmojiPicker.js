import { useState } from 'react';
import { Popover } from 'antd';
import { SmileOutlined } from '@ant-design/icons';

const categories = {
    心情: '😀😁😂😃😄😅😆😇😉😊🙂🙃🤣🫠😍😗😘😙😚🤩🥰🥲😋😛😜😝🤑🤪🤔🤗🤫🤭🫡🫢🫣',
    互动: '👍👏🙌🤝🙏👌💪👋🙋🎉🎊💯💡🔔💚💛💌✨🌟🔥✅',
    阅读: '📚📖📕📗📘📙📓📔🔖📝📌🔎📜📃💬🌿🍂🍵🌙🌸🌱',
};

export default function EmojiPicker({ editor, text, onChange, disabled }) {
    const [category, setCategory] = useState('心情');
    const [open, setOpen] = useState(false);
    const input = editor.current;
    const start = input?.selectionStart ?? text.length;
    const end = input?.selectionEnd ?? start;
    const remaining = (input?.maxLength ?? 100) - text.length + end - start;

    function insert(emoji) {
        onChange(text.slice(0, start) + emoji + text.slice(end));
        setOpen(false);
        requestAnimationFrame(() => {
            if (!input?.isConnected) return;
            input.focus();
            input.setSelectionRange(start + emoji.length, start + emoji.length);
        });
    }

    const panel = (
        <div className="board-picker" onKeyDown={event => {
            if (event.key === 'Escape') { setOpen(false); input.focus(); }
        }}>
            <div className="board-emoji-tabs" role="group" aria-label="表情分类">
                {Object.keys(categories).map(name => (
                    <button type="button" key={name} aria-pressed={category === name}
                        onClick={() => setCategory(name)}>{name}</button>
                ))}
            </div>
            <div className="board-emoji">
                {Array.from(categories[category], emoji => (
                    <button type="button" key={emoji} onClick={() => insert(emoji)}
                        disabled={disabled || remaining < emoji.length}>{emoji}</button>
                ))}
            </div>
        </div>
    );
    return (
        <Popover content={panel} trigger="click" placement="bottomLeft" open={open && !disabled}
            onOpenChange={setOpen}>
            <button type="button" className="board-tool" disabled={disabled} aria-expanded={open}>
                <SmileOutlined aria-hidden="true" />表情
            </button>
        </Popover>
    );
}

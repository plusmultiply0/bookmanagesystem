export default function Monogram({ name }) {
    const initial = Array.from(name || '读')[0];
    return <span aria-hidden="true" className={'board-avatar tone-' + initial.codePointAt(0) % 4}>
        {initial.toUpperCase()}
    </span>;
}

import { useEffect, useState } from 'react';
import './Summary.css';

export function useClock() {
    const [now, setNow] = useState(Date.now);
    useEffect(() => {
        const tick = () => setNow(Date.now());
        const timer = setInterval(tick, 60000);
        window.addEventListener('focus', tick);
        return () => {
            clearInterval(timer);
            window.removeEventListener('focus', tick);
        };
    }, []);
    return now;
}

export function Summary({ label, metrics, active, onSelect }) {
    return (
        <section className="loan-summary" aria-label={label}>
            {metrics.map(([key, name, Icon, value, unit, tone]) => {
                const Tag = onSelect ? 'button' : 'div';
                const props = onSelect ? { type: 'button', 'aria-pressed': key === active,
                    onClick: () => onSelect(key === active ? 'all' : key) } : {};
                return (
                    <Tag key={key} className={'loan-metric ' + tone} {...props}>
                        <Icon aria-hidden="true" />
                        <span>{name}</span>
                        <strong>{value ?? '—'}<small>{unit}</small></strong>
                    </Tag>
                );
            })}
        </section>
    );
}

export function Badge({ tone, children }) {
    return <span className={'loan-badge ' + tone}>{children}</span>;
}

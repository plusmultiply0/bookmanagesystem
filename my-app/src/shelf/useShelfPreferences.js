import { useState } from 'react';
import { orders } from './query';

function readPreferences(key) {
    try {
        const saved = JSON.parse(localStorage.getItem(key));
        return {
            grid: saved?.grid !== false,
            order: Object.keys(orders).includes(saved?.order) ? saved.order : 'recent',
        };
    } catch {
        return { grid: true, order: 'recent' };
    }
}

export default function useShelfPreferences(username) {
    const key = 'shelf.view.' + username;
    const [settings, setSettings] = useState(() => readPreferences(key));

    function update(change) {
        const next = { ...settings, ...change };
        setSettings(next);
        try {
            localStorage.setItem(key, JSON.stringify(next));
        } catch {
            // 存储空间不足时，保留本次浏览的选择。
        }
    }

    return { ...settings, setGrid: grid => update({ grid }), setOrder: order => update({ order }) };
}

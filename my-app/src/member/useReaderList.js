import { useCallback, useEffect, useState } from 'react';

export default function useReaderList(load, username) {
    const [items, setItems] = useState(null);
    const [failed, setFailed] = useState(false);
    const [attempt, setAttempt] = useState(0);
    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        setItems(null);
        setFailed(false);
        load(username, signal).then(({ data }) => {
            if (!Array.isArray(data)) throw new Error();
            if (!signal.aborted) setItems(data);
        }).catch(() => {
            if (!signal.aborted) setFailed(true);
        });
        return () => controller.abort();
    }, [username, attempt, load]);

    const retry = useCallback(() => setAttempt(n => n + 1), []);
    return { items, setItems, failed, retry };
}

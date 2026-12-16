import { useEffect, useState } from 'react';
import { memberApi } from '../api/session';
import { baseURL } from '../api/base';

export function useAdminData(path, params, revision) {
    const url = '/api/admin/' + path + '?' + new URLSearchParams(params);
    const [result, setResult] = useState({});
    const [retry, setRetry] = useState(0);
    const key = JSON.stringify([url, revision, retry]);
    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        memberApi.get(url, { signal, timeout: 30000 }).then(({ data }) => {
            if (!signal.aborted) setResult({ key, data });
        }).catch(error => {
            if (!signal.aborted) setResult({ key, error: error.response?.data?.msg || '数据暂时无法加载，请检查服务。' });
        });
        return () => controller.abort();
    }, [url, key]);
    if (key !== result.key) return { fallback: <p className="adm-empty" role="status">正在读取数据…</p> };
    if (result.error) return { fallback: <p className="adm-empty" role="alert">
        {result.error} <button className="adm-text" onClick={() => setRetry(r => r + 1)}>重试</button></p> };
    return result;
}

export const number = n => (n || 0).toLocaleString('zh-CN');

export function Cover({ book, version }) {
    const [broken, setBroken] = useState(false);
    return !book.isbn || broken ? <i className="adm-cover">书</i> :
        <img className="adm-cover" alt="" loading="lazy" onError={() => setBroken(true)}
            src={baseURL + '/images/' + encodeURIComponent(book.isbn) + '.jpg' + (version ? '?v=' + version : '')} />;
}

export function Tabs({ options, value, onChange, name }) {
    return <div className="adm-tabs" role="group" aria-label={name}>
        {Object.entries(options).map(([k, label]) => <button key={k} type="button" aria-pressed={k === value}
            onClick={() => onChange(k)}>{label}</button>)}
    </div>;
}

import { useState } from 'react';
import { CloseCircleFilled, SearchOutlined } from '@ant-design/icons';
import suggestions from '../components/searchSuggestions';
import './CatalogSearch.css';

const modes = { keyword: '关键词搜索', semantic: 'AI 语义搜索', hybrid: 'AI 混合检索', qa: 'AI 智能问答' };
const shortLabels = { keyword: '关键词', semantic: 'AI 语义', hybrid: 'AI 混合', qa: 'AI 问答' };
const fields = { name: '书名', author: '作者', isbn: 'ISBN', type: '类别', publisher: '出版社' };

function recentTerms(key) {
    try {
        const saved = JSON.parse(sessionStorage.getItem(key));
        return Array.isArray(saved) ? saved.filter(value => typeof value === 'string').slice(0, 4) : [];
    } catch {
        return [];
    }
}

function Query({ search, username }) {
    const { mode, field, keyword, handleSearch, handleFieldChange, handleChange,
        handleCompositionStart, handleCompositionEnd } = search;
    const exact = mode === 'keyword';
    const prefix = username ? 'catalog.reader.' + encodeURIComponent(username) + '.' : 'catalog.recent.';
    const historyKey = prefix + (exact ? field : mode);
    const [history, setHistory] = useState(() => recentTerms(historyKey));
    const examples = exact && field !== 'name' ? [] : suggestions[mode];
    const placeholder = exact ? '输入' + fields[field] + '关键词'
        : mode === 'semantic' ? '描述一下你想看的书' : '输入书名、作者或阅读偏好';

    function remember(terms) {
        setHistory(terms);
        try {
            sessionStorage.setItem(historyKey, JSON.stringify(terms));
        } catch {
            // 浏览器禁止存储时，仍可正常检索。
        }
    }

    function submit(value) {
        const term = value.trim();
        if (term) remember([term, ...history.filter(item => item !== term)].slice(0, 4));
        handleSearch(term);
    }

    return (
        <>
            <form role="search" className="library-query" onSubmit={event => {
                event.preventDefault();
                submit(keyword);
            }}>
                {exact ? <select aria-label="搜索字段" value={field}
                    onChange={event => handleFieldChange(event.target.value)}>
                    {Object.entries(fields).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                </select> : <SearchOutlined aria-hidden="true" />}
                <input aria-label="搜索图书" placeholder={placeholder} value={keyword}
                    maxLength={exact ? 100 : 200} onChange={handleChange}
                    onCompositionStart={handleCompositionStart} onCompositionEnd={handleCompositionEnd} />
                {keyword && <button type="button" className="clear-query" aria-label="清空搜索"
                    onClick={() => handleSearch('')}><CloseCircleFilled /></button>}
                <button type="submit"><SearchOutlined aria-hidden="true" />搜索</button>
            </form>
            {(history.length > 0 || examples.length > 0) && <div className="quick-terms">
                <span>{history.length ? '最近搜索' : '试试搜'}</span>
                {(history.length ? history : examples).map(term =>
                    <button key={term} onClick={() => submit(term)} title={term}>{term}</button>)}
                {!!history.length && <button onClick={() => remember([])}>清空历史</button>}
            </div>}
        </>
    );
}

export default function CatalogSearch({ search, username }) {
    return (
        <div className="catalog-search">
            <div className="library-modes" role="radiogroup" aria-label="搜索模式">
                {Object.entries(modes).map(([mode, label]) => (
                    <label key={mode}>
                        <input type="radio" name="mode" aria-label={label} checked={mode === search.mode}
                            onChange={() => search.handleModeChange(mode)} />
                        <span className="mode-long">{label}</span>
                        <span className="mode-short" aria-hidden="true">{shortLabels[mode]}</span>
                    </label>
                ))}
            </div>
            {search.mode !== 'qa' && <Query key={search.mode + search.field} search={search} username={username} />}
        </div>
    );
}

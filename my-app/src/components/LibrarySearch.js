import { useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { SearchOutlined } from '@ant-design/icons';
import './LibrarySearch.css';

const suggestions = {
    keyword: ['三体', '白夜行', '天龙八部', '浪潮之巅'],
    semantic: ['关于外星文明的小说', '探索内心的心理学读物'],
};

function searchUrl(mode, q) {
    return `/preview/books?${new URLSearchParams({ mode, q })}`;
}

export default function LibrarySearch() {
    const navigate = useNavigate();
    const composing = useRef(false);
    const [mode, setMode] = useState('keyword');
    const semantic = mode === 'semantic';

    function submit(event) {
        event.preventDefault();
        if (composing.current) return;
        const input = event.currentTarget.elements.q;
        const q = input.value.trim();
        if (!q) {
            input.focus();
            return;
        }
        navigate(searchUrl(mode, q));
    }

    return (
        <form className="library-search" role="search" onSubmit={submit}>
            <div className="library-modes" role="radiogroup" aria-label="搜索模式">
                <label>
                    <input type="radio" name="mode" checked={!semantic} onChange={() => setMode('keyword')} />
                    <span>关键词搜索</span>
                </label>
                <label>
                    <input type="radio" name="mode" checked={semantic} onChange={() => setMode('semantic')} />
                    <span>
                        <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">
                            <path d="M10 4Q11 12 19 13Q11 14 10 22Q9 14 1 13Q9 12 10 4ZM18 0Q18.5 4.5 23 5Q18.5 5.5 18 10Q17.5 5.5 13 5Q17.5 4.5 18 0Z"/>
                        </svg>
                        AI 语义搜索
                    </span>
                </label>
            </div>
            <div className="library-query">
                <SearchOutlined aria-hidden="true" />
                <input
                    key={mode}
                    type="search"
                    name="q"
                    aria-label="搜索图书"
                    placeholder={semantic ? '描述你想读的书' : '输入书名关键词'}
                    maxLength={semantic ? 200 : 100}
                    onCompositionStart={() => { composing.current = true; }}
                    onCompositionEnd={() => { composing.current = false; }}
                />
                <button type="submit">搜索</button>
            </div>
            <div className="library-examples">
                <span>试试搜</span>
                {suggestions[mode].map(text => (
                    <Link key={text} to={searchUrl(mode, text)}>{text}</Link>
                ))}
            </div>
        </form>
    );
}

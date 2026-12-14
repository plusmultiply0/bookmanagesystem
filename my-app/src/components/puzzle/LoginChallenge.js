import { CheckCircleFilled, LoadingOutlined, ReloadOutlined } from '@ant-design/icons';
import axios from 'axios';
import { useCallback, useEffect, useRef, useState } from 'react';
import { baseURL } from '../../api/books';
import PuzzleDialog from './PuzzleDialog';
import PuzzleSlider from './PuzzleSlider';
import './LoginChallenge.css';

const endpoint = baseURL + '/login/captcha';

export default function LoginChallenge({ identity, onCancel, onVerified, onLock }) {
    const [puzzle, setPuzzle] = useState(null);
    const [phase, setPhase] = useState('loading');
    const [message, setMessage] = useState('');
    const scene = useRef(null);
    const request = useRef(null);
    const timer = useRef(null);
    const busy = ['loading', 'checking', 'success', 'miss'].includes(phase);

    const cancel = useCallback(() => {
        request.current?.abort();
        window.clearTimeout(timer.current);
    }, []);

    function fail(text) {
        setPhase('error');
        setMessage(text);
    }

    const reportFailure = useCallback((error, fallback) => {
        const { status, data } = error.response || {};
        if (status === 429 && data?.kind === 'credentials') {
            onLock(data.retryAfter);
        } else if (status === 429) {
            fail(`请求过于频繁，请在 ${data?.retryAfter || 60} 秒后重试`);
        } else {
            fail(fallback);
        }
    }, [onLock]);

    const refresh = useCallback(async () => {
        cancel();
        request.current = new AbortController();
        const { signal } = request.current;
        setPuzzle(null);
        setPhase('loading');
        setMessage('');
        try {
            const { data } = await axios.post(endpoint, {
                username: identity.username, isAdmin: identity.isAdmin, previous: scene.current,
            }, { timeout: 12000, signal });
            if (signal.aborted) return;
            if (!data?.challengeId || !data.background || !data.piece) throw new Error();
            scene.current = data.scene;
            setPuzzle(data);
            setPhase('ready');
            timer.current = window.setTimeout(() => fail('拼图已过期，请换一张'), data.expiresIn * 1000);
        } catch (error) {
            if (!signal.aborted) reportFailure(error, '拼图加载失败，请重试');
        }
    }, [identity, cancel, reportFailure]);

    useEffect(() => {
        if (identity) refresh();
        return cancel;
    }, [identity, refresh, cancel]);

    async function verify(x) {
        if (phase !== 'ready') return;
        window.clearTimeout(timer.current);
        const { signal } = request.current;
        setPhase('checking');
        try {
            const { data } = await axios.post(endpoint + '/verify', {
                username: identity.username, isAdmin: identity.isAdmin, challengeId: puzzle.challengeId, x,
            }, { timeout: 12000, signal });
            if (signal.aborted) return;
            if (!data?.captchaToken) throw new Error();
            setPhase('success');
            timer.current = window.setTimeout(() => onVerified(data.captchaToken), 480);
        } catch (error) {
            if (signal.aborted) return;
            const status = error.response?.status;
            if (status === 422) {
                setPhase('miss');
                timer.current = window.setTimeout(refresh, 950);
            } else if (status === 410) {
                fail('拼图已过期，请换一张');
            } else {
                reportFailure(error, '验证服务暂时不可用，请重试');
            }
        }
    }

    return (
        <PuzzleDialog open={Boolean(identity)} busy={busy} onRefresh={refresh}
            onCancel={() => { cancel(); onCancel(); }}>
            <div className={'puzzle-stage is-' + phase}>
                {phase === 'error' || !puzzle ? (
                    <div className="puzzle-placeholder" role="status">
                        {phase === 'error' ? <>
                            {message}
                            <button type="button" onClick={refresh}><ReloadOutlined />重新加载</button>
                        </> : <><LoadingOutlined />正在加载拼图…</>}
                    </div>
                ) : (
                    <PuzzleSlider key={puzzle.challengeId} puzzle={puzzle} disabled={busy}
                        onSubmit={verify} onImageError={() => {
                            cancel();
                            fail('图片加载失败，请重试');
                        }} />
                )}
                <div role="status" className="puzzle-feedback">
                    {phase === 'checking' && <><LoadingOutlined />正在验证…</>}
                    {phase === 'success' && <><CheckCircleFilled />验证通过，正在登录</>}
                    {phase === 'miss' && '未对齐，请再试一次'}
                </div>
            </div>
            <p className="puzzle-help" id="puzzle-instructions">
                也可点按缺口中心，或用方向键移动、回车确认
            </p>
        </PuzzleDialog>
    );
}

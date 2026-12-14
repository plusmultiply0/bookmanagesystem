import '@testing-library/jest-dom';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import axios from 'axios';
import LoginChallenge from './LoginChallenge';

jest.mock('axios', () => ({ create: () => ({}), post: jest.fn() }));

const identity = { username: '读者甲', isAdmin: false };
const picture = {
    background: 'scene.jpg', piece: 'piece.png', scene: 0, width: 800, height: 360,
    size: 128, y: 110, challengeId: 'one', expiresIn: 120,
};

beforeAll(() => {
    const getStyle = window.getComputedStyle;
    window.getComputedStyle = element => getStyle(element);
});

beforeEach(() => { axios.post.mockReset(); });

function openPuzzle() {
    const handlers = { onVerified: jest.fn(), onCancel: jest.fn(), onLock: jest.fn() };
    const view = render(<LoginChallenge identity={identity} {...handlers} />);
    return { ...handlers, ...view };
}

async function keyboardSubmit() {
    const slider = await screen.findByRole('slider');
    fireEvent.keyDown(slider, { key: 'ArrowRight', shiftKey: true });
    fireEvent.keyDown(slider, { key: 'ArrowLeft' });
    fireEvent.keyDown(slider, { key: 'Enter' });
}

test('只发送账号和身份，换图后焦点跟随新滑块，验证成功只提交一次凭证', async () => {
    axios.post.mockResolvedValueOnce({ data: picture })
        .mockResolvedValueOnce({ data: { ...picture, challengeId: 'two', scene: 1 } })
        .mockResolvedValueOnce({ data: { captchaToken: 'ticket' } });
    const { onVerified } = openPuzzle();
    const first = await screen.findByRole('slider');
    await waitFor(() => expect(first).toHaveFocus());
    expect(axios.post.mock.calls[0][1]).toEqual({ ...identity, previous: null });
    fireEvent.click(screen.getByText('换一张'));
    await waitFor(() => expect(first).not.toBeInTheDocument());
    await waitFor(() => expect(screen.getByRole('slider')).toHaveFocus());
    expect(axios.post.mock.calls[1][1].previous).toBe(0);
    await keyboardSubmit();
    await screen.findByText(/验证通过/);
    expect(axios.post.mock.calls[2][1]).toEqual({ ...identity, challengeId: 'two', x: 24 });
    await waitFor(() => expect(onVerified).toHaveBeenCalledWith('ticket'));
    expect(onVerified).toHaveBeenCalledTimes(1);
});

test('加载失败可重试，关闭后忽略迟到的验证响应', async () => {
    let resolve;
    axios.post.mockRejectedValueOnce(new Error('offline'))
        .mockResolvedValueOnce({ data: picture })
        .mockImplementationOnce(() => new Promise(done => { resolve = done; }));
    const { onCancel, onVerified } = openPuzzle();
    fireEvent.click(await screen.findByText('重新加载'));
    await keyboardSubmit();
    fireEvent.click(screen.getByLabelText('关闭验证'));
    expect(onCancel).toHaveBeenCalled();
    expect(axios.post.mock.calls[2][2].signal.aborted).toBe(true);
    await act(async () => resolve({ data: { captchaToken: 'late' } }));
    expect(screen.queryByText(/验证通过/)).not.toBeInTheDocument();
    expect(onVerified).not.toHaveBeenCalled();
});

test('服务端报告题目过期时保留换图入口', async () => {
    axios.post.mockResolvedValueOnce({ data: picture }).mockRejectedValueOnce({ response: { status: 410 } });
    const { onVerified } = openPuzzle();
    await keyboardSubmit();
    expect(await screen.findByText(/拼图已过期/)).toBeVisible();
    expect(screen.getByText('换一张')).toBeEnabled();
    expect(onVerified).not.toHaveBeenCalled();
});

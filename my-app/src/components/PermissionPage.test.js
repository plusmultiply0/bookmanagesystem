import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { ProtectedRoute } from '../other';
import PermissionPage from './PermissionPage';

function LoginTarget() {
    const { state } = useLocation();
    return <h1>{state?.adminLogin ? '管理员身份' : '读者身份'}</h1>;
}

function openPage(path) {
    render(
        <MemoryRouter initialEntries={[path]}>
            <Routes>
                <Route path="/permissionerror" element={<PermissionPage />} />
                <Route path="/home/self" element={<ProtectedRoute>个人中心</ProtectedRoute>} />
                <Route path="/home/admin" element={<ProtectedRoute><PermissionPage adminOnly /></ProtectedRoute>} />
                <Route path="/login" element={<LoginTarget />} />
            </Routes>
        </MemoryRouter>
    );
}

beforeEach(() => localStorage.clear());

test.each(['', '读者甲'])('未登录或缺少令牌时提供登录和公开入口，用户名 %s', username => {
    if (username) localStorage.setItem('loggedUser', username);
    openPage('/home/self');
    expect(screen.getByRole('heading', { name: '请先登录' })).toBeVisible();
    expect(screen.queryByText('个人中心')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: '返回首页' })).toHaveAttribute('href', '/');
    expect(screen.getByRole('link', { name: '访客浏览' })).toHaveAttribute('href', '/preview/books');
    expect(screen.getByRole('link', { name: '立即注册' })).toHaveAttribute('href', '/register');
    fireEvent.click(screen.getByRole('link', { name: '前往登录' }));
    expect(screen.getByText('读者身份')).toBeVisible();
});

test('读者进入管理中心可返回馆藏或切换登录身份，保留原会话', () => {
    localStorage.setItem('loggedUser', '读者甲');
    localStorage.setItem('loggedToken', 'example');
    openPage('/home/admin');
    expect(screen.getByRole('heading', { name: '需要管理员权限' })).toBeVisible();
    expect(screen.getByRole('link', { name: '返回馆藏' })).toHaveAttribute('href', '/home/bookList');
    fireEvent.click(screen.getByRole('link', { name: '管理员登录' }));
    expect(screen.getByText('管理员身份')).toBeVisible();
    expect(localStorage.getItem('loggedToken')).toBe('example');
    expect(localStorage.getItem('admin')).toBeNull();
});

test('已登录时直接访问权限页不会重复提示先登录', () => {
    localStorage.setItem('loggedUser', '读者甲');
    localStorage.setItem('loggedToken', 'example');
    openPage('/permissionerror');
    expect(screen.getByRole('heading', { name: '当前账号无权访问' })).toBeVisible();
    expect(screen.getByRole('link', { name: '切换账号' })).toHaveAttribute('href', '/login');
});

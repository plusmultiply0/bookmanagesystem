import axios from 'axios';
import logout from '../utils/logout';

import { baseURL } from './base';
const client = axios.create({ baseURL, timeout: 10000 });

async function request(method, url, args, config) {
    const token = localStorage.getItem('loggedToken');
    if (new URL(url, baseURL).origin !== baseURL) throw new Error('无效的账号服务地址');
    if (token) {
        config = { ...config, headers: { ...config?.headers, Authorization: 'Bearer ' + token } };
    }
    try {
        return await client[method](url, ...args, ...(config ? [config] : []));
    } catch (error) {
        // 其他标签页可能已切换账号，旧请求不能清除新会话。
        if (error.response?.status === 401 && token === localStorage.getItem('loggedToken') &&
            localStorage.getItem('loggedUser')) {
            logout();
            window.location.replace('/login?expired=1');
        }
        throw error;
    }
}

export const memberApi = {
    get: (url, config) => request('get', url, [], config),
    post: (url, body, config) => request('post', url, [body], config),
};

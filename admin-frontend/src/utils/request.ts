import axios from 'axios';
import { message } from 'antd';

const request = axios.create({
    baseURL: '/ark-h5',
    timeout: 10000,
});

// 请求拦截器
request.interceptors.request.use(
    (config) => {
        const token = localStorage.getItem('admin_token');
        if (token) {
            config.headers.Authorization = `Bearer ${token}`;
        }
        return config;
    },
    (error) => {
        return Promise.reject(error);
    }
);

// 响应拦截器
request.interceptors.response.use(
    (response) => {
        const { data } = response;
        // 如果后端返回 success: false，但 HTTP 状态码为 200
        if (data && data.success === false) {
            if (data.error === "未登录" || data.error === "未登录，请先登录") {
                localStorage.removeItem('admin_token');
                window.location.href = '/ark-h5/admin/login';
            } else {
                message.error(data.error || '请求失败');
            }
            return Promise.reject(new Error(data.error || 'Error'));
        }
        return data;
    },
    (error) => {
        // 处理 HTTP 状态码非 200 的情况
        if (error.response) {
            if (error.response.status === 401 || error.response.status === 403) {
                localStorage.removeItem('admin_token');
                message.error(error.response.data?.error || '登录已过期或无权限，请重新登录');
                window.location.href = '/ark-h5/admin/login';
            } else {
                message.error(error.response.data?.error || '服务器异常');
            }
        } else {
            message.error('网络异常，请稍后重试');
        }
        return Promise.reject(error);
    }
);

export default request;

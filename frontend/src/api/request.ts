/**
 * HTTP 请求封装
 */

const BASE_URL = import.meta.env.VITE_API_BASE_URL || '';

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE';
  body?: Record<string, any>;
  params?: Record<string, string>;
  headers?: Record<string, string>;
}

export class RequestError extends Error {
  status: number;
  data: any;
  constructor(message: string, status: number, data?: any) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

export async function request<T = any>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const { method = 'POST', body, params, headers = {} } = options;

  let url = `${BASE_URL}${path}`;
  if (params) {
    const searchParams = new URLSearchParams(params);
    url += `?${searchParams.toString()}`;
  }

  const fetchOptions: RequestInit = {
    method,
    headers: {
      'Content-Type': 'application/json',
      ...headers,
    },
  };

  // 自动注入 JWT Token（如已登录）
  const token = localStorage.getItem('auth_token');
  if (token) {
    (fetchOptions.headers as Record<string, string>)['Authorization'] = `Bearer ${token}`;
  }

  if (body && method !== 'GET') {
    fetchOptions.body = JSON.stringify(body);
  }

  const response = await fetch(url, fetchOptions);

  if (!response.ok) {
    const errorData = await response.json().catch(() => null);

    // 401 未授权：清除过期登录态，跳转登录页
    if (response.status === 401) {
      localStorage.removeItem('auth_token');
      localStorage.removeItem('auth_user');
      // 防抖：避免并发请求重复跳转
      if (!window.__redirectingToLogin) {
        window.__redirectingToLogin = true;
        const basename = '/ark-h5';
        const loginPath = `${basename}/auth`;
        // 不在登录页时才跳转
        if (!window.location.pathname.endsWith('/auth')) {
          window.location.href = loginPath;
        }
        setTimeout(() => { window.__redirectingToLogin = false; }, 2000);
      }
    }

    throw new RequestError(
      `请求失败: ${response.status}`,
      response.status,
      errorData
    );
  }

  const data = await response.json();

  // 检查火山引擎 API 返回的业务错误
  if (data?.ResponseMetadata?.Error) {
    const errInfo = data.ResponseMetadata.Error;
    const errMsg = `[${data.ResponseMetadata?.Action}] ${errInfo.Code || ''}: ${errInfo.Message || 'Unknown error'}`;
    console.error('[API Error]', errMsg, data);
    throw new RequestError(errMsg, 200, data);
  }

  // 记录 RequestId 用于调试
  if (data?.ResponseMetadata?.RequestId) {
    const action = data.ResponseMetadata.Action;
    console.log(`[API] ${action} RequestId:`, data.ResponseMetadata.RequestId);
    if (action === 'StartVoiceChat') {
      sessionStorage.setItem('RequestID', data.ResponseMetadata.RequestId);
      // 检测"任务已启动"的重复调用警告
      if (typeof data.Result === 'string' && data.Result.includes('has been started')) {
        console.warn('[API] StartVoiceChat: 任务已在运行中（可能残留会话），Result:', data.Result);
      }
    }
  }

  // 兼容火山引擎 API 返回格式
  if (data?.Result !== undefined) {
    return data.Result as T;
  }

  return data as T;
}

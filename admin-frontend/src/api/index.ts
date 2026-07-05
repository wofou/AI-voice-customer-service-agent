import request from '../utils/request';

export const authApi = {
    // 登录 (普通用户与管理员通用，由服务端及 AdminAuthMiddleware 在后续业务控制权限)
    login: (data: any) => request.post('/api/auth/login', data),
    // 获取当前登录用户信息
    getMe: () => request.get('/api/auth/me'),
};

export const adminApi = {
    // 看板
    getDashboard: () => request.get('/api/admin/dashboard'),
    // 用户列表
    getUsers: (params: any) => request.get('/api/admin/users', { params }),
    // 修改用户
    updateUser: (id: number, data: any) => request.patch(`/api/admin/users/${id}`, data),
    // 会话列表
    getConversations: (params: any) => request.get('/api/admin/conversations', { params }),
    // 会话详情（消息列表）
    getConversationDetail: (id: number) => request.get(`/api/admin/conversations/${id}`),
    // 反馈列表
    getFeedbacks: (params: any) => request.get('/api/admin/feedbacks', { params }),
    // 删除反馈
    deleteFeedback: (index: number) => request.delete(`/api/admin/feedbacks/${index}`),
};

export const aiConfigApi = {
    // 场景列表
    getList: () => request.get('/api/admin/ai-configs'),
    // 详情
    getDetail: (id: number) => request.get(`/api/admin/ai-configs/${id}`),
    // 创建
    create: (data: any) => request.post('/api/admin/ai-configs', data),
    // 更新
    update: (id: number, data: any) => request.put(`/api/admin/ai-configs/${id}`, data),
    // 删除
    delete: (id: number) => request.delete(`/api/admin/ai-configs/${id}`),
    // 设为默认
    setDefault: (id: number) => request.put(`/api/admin/ai-configs/${id}/default`),
    // 通用图片上传（管理后台）
    uploadImage: (file: File, prefix: string = 'bot-icons') => {
        const formData = new FormData();
        formData.append('file', file);
        formData.append('prefix', prefix);
        return request.post('/api/admin/upload', formData, {
            headers: { 'Content-Type': 'multipart/form-data' },
            timeout: 30000,
        });
    },
};

export const knowledgeApi = {
    // 知识库文档列表
    getDocs: (params: any): Promise<any> => request.get('/api/admin/knowledge/docs', { params }),
    // 添加知识库文档（URL 或 纯文本）
    addDoc: (data: any): Promise<any> => request.post('/api/admin/knowledge/docs', data),
    // 删除知识库文档
    deleteDoc: (id: string): Promise<any> => request.delete(`/api/admin/knowledge/docs/${id}`),
    // 检索测试
    searchTest: (data: { query: string; limit?: number }): Promise<any> => request.post('/api/admin/knowledge/search-test', data),
};

export const tokenUsageApi = {
    // 总览
    getOverview: (): Promise<any> => request.get('/api/admin/token-usage/overview'),
    // 按天趋势
    getDailyStats: (days: number = 30): Promise<any> => request.get('/api/admin/token-usage/daily', { params: { days } }),
    // 用户排行
    getUserStats: (days: number = 30, limit: number = 50): Promise<any> => request.get('/api/admin/token-usage/users', { params: { days, limit } }),
};

export const analysisApi = {
    // 获取差评统计和预览列表
    getBadCases: (days: number = 7): Promise<any> => request.get('/api/admin/analysis/bad-cases', { params: { days } }),
    // SSE 流式接口的 URL（差评诊断）
    getAnalysisStreamUrl: (days: number = 7) => `${request.defaults.baseURL || ''}/api/admin/analysis/prompt-optimization-stream?days=${days}`,
    // SSE 流式接口的 URL（运营全景分析）
    getDailyReportStreamUrl: (days: number = 7) => `${request.defaults.baseURL || ''}/api/admin/analysis/daily-report-stream?days=${days}`
};

export const ragLogApi = {
    // RAG 日志列表
    getList: (params: { page?: number; page_size?: number; intent?: string; days?: number }): Promise<any> =>
        request.get('/api/admin/rag-logs/list', { params }),
    // RAG 分析统计
    getAnalysis: (days: number = 7): Promise<any> =>
        request.get('/api/admin/rag-logs/analysis', { params: { days } }),
};

export const businessFactApi = {
    // 列表
    getList: (): Promise<any> => request.get('/api/admin/business-facts'),
    // 创建
    create: (data: any): Promise<any> => request.post('/api/admin/business-facts', data),
    // 更新
    update: (id: number, data: any): Promise<any> => request.put(`/api/admin/business-facts/${id}`, data),
    // 删除
    delete: (id: number): Promise<any> => request.delete(`/api/admin/business-facts/${id}`),
};

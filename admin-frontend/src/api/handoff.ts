import request from '../utils/request';

// ========================
// 接口定义 (TypeScript)
// ========================

export interface HandoffRequest {
    id: number;
    session_id: number | null;
    user_id: number | null;
    reason: string;
    priority: 'normal' | 'urgent';
    status: 'pending' | 'claimed' | 'resolved' | 'expired';
    claimed_by: number | null;
    claimed_at: string | null;
    resolved_at: string | null;
    note: string | null;
    created_at: string;
}

export interface HandoffDetail extends HandoffRequest {
    conversation?: Array<{
        role: string;
        content: string;
        created_at: string | null;
    }>;
    user_info?: {
        id: number;
        nickname: string | null;
        phone: string | null;
    };
}

export interface HandoffStats {
    today_pending: number;
    today_claimed: number;
    today_resolved: number;
    today_total: number;
    avg_response_minutes: number;
    total_all: number;
}

export interface PaginatedResult<T> {
    success: boolean;
    data: {
        items: T[];
        total: number;
        page: number;
        page_size: number;
    };
}

export interface BaseResponse {
    success: boolean;
    message?: string;
    error?: string;
}

// ========================
// API 请求方法
// ========================

/** 获取转接请求列表 */
export const getHandoffRequests = (params: {
    page: number;
    page_size: number;
    status?: string;
    priority?: string;
}) => {
    return request.get<any, PaginatedResult<HandoffRequest>>('/api/admin/handoff/requests', { params });
};

/** 获取单个请求详情（含对话上下文） */
export const getHandoffDetail = (id: number) => {
    return request.get<any, { success: boolean; data: HandoffDetail; error?: string }>(`/api/admin/handoff/requests/${id}`);
};

/** 认领请求 */
export const claimHandoff = (id: number) => {
    return request.put<any, BaseResponse>(`/api/admin/handoff/requests/${id}/claim`);
};

/** 标记已解决 */
export const resolveHandoff = (id: number, note?: string) => {
    return request.put<any, BaseResponse>(`/api/admin/handoff/requests/${id}/resolve`, null, {
        params: note ? { note } : undefined,
    });
};

/** 获取统计数据 */
export const getHandoffStats = () => {
    return request.get<any, { success: boolean; data: HandoffStats }>('/api/admin/handoff/stats');
};

// ========================
// 实时聊天消息 API
// ========================

export interface HandoffMessage {
    id: number;
    handoff_id: number;
    sender_role: 'user' | 'agent';
    content: string;
    is_read: boolean;
    created_at: string;
}

/** 获取聊天消息历史（支持增量轮询） */
export const getHandoffMessages = (id: number, afterId: number = 0) => {
    return request.get<any, { success: boolean; data: HandoffMessage[] }>(
        `/api/admin/handoff/requests/${id}/messages`,
        { params: { after_id: afterId } },
    );
};

/** 管理员发送消息 */
export const sendHandoffMessage = (id: number, content: string) => {
    return request.post<any, { success: boolean; data?: HandoffMessage; error?: string }>(
        `/api/admin/handoff/requests/${id}/messages`,
        { content },
    );
};

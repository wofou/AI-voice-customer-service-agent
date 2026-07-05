import request from '../utils/request';

// ========================
// 接口定义 (TypeScript)
// ========================

export interface TagRule {
    id: number;
    tag_name: string;
    rule_type: 'keyword' | 'llm';
    config_json: any;
    priority: number;
    is_active: boolean;
    description: string;
    created_at: string;
    updated_at: string;
}

export interface Lead {
    id: number;
    user_id: number | null;
    session_id: number;
    tags: string[];
    source: string;
    summary: string | null;
    evidence: string | null;
    rule_snapshot: any;
    status: 'pending' | 'confirmed' | 'rejected';
    created_at: string;
}

export interface FollowTask {
    id: number;
    lead_id: number;
    title: string;
    description: string | null;
    priority: 'low' | 'medium' | 'high' | 'urgent';
    status: 'todo' | 'in_progress' | 'done' | 'cancelled';
    assignee_id: number | null;
    due_at: string | null;
    completed_at: string | null;
    created_at: string;
}

export interface PaginatedResult<T> {
    success: boolean;
    data: {
        items: T[];
        total: number;
        page: number;
        page_size: number;
    };
    error?: string;
    message?: string;
}

export interface BaseResponse {
    success: boolean;
    message?: string;
    error?: string;
}

// ========================
// API 请求方法
// ========================

// --- Tag Rules ---
export const getTagRules = (params: { page: number; page_size: number }) => {
    return request.get<any, PaginatedResult<TagRule>>('/api/admin/crm/tag-rules', { params });
};

export const createTagRule = (data: Partial<TagRule>) => {
    return request.post<any, { success: boolean; data: TagRule; error?: string }>('/api/admin/crm/tag-rules', data);
};

export const updateTagRule = (id: number, data: Partial<TagRule>) => {
    return request.put<any, { success: boolean; data: TagRule; error?: string }>(`/api/admin/crm/tag-rules/${id}`, data);
};

export const deleteTagRule = (id: number) => {
    return request.delete<any, BaseResponse>(`/api/admin/crm/tag-rules/${id}`);
};

// --- Leads ---
export const getLeads = (params: { page: number; page_size: number; tag?: string; status?: string }) => {
    return request.get<any, PaginatedResult<Lead>>('/api/admin/crm/leads', { params });
};

export const getLeadDetail = (id: number) => {
    return request.get<any, { success: boolean; data: Lead; error?: string }>(`/api/admin/crm/leads/${id}`);
};

export const updateLeadStatus = (id: number, status: string) => {
    return request.put<any, BaseResponse>(`/api/admin/crm/leads/${id}/status`, null, { params: { status } });
};

// --- Follow Tasks ---
export const getTasks = (params: { page: number; page_size: number; status?: string; priority?: string }) => {
    return request.get<any, PaginatedResult<FollowTask>>('/api/admin/crm/tasks', { params });
};

export const updateTaskStatus = (id: number, status: string) => {
    return request.put<any, BaseResponse>(`/api/admin/crm/tasks/${id}/status`, null, { params: { status } });
};

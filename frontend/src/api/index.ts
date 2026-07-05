/**
 * API 接口统一管理
 * 支持多用户隔离：startVoiceChat / stopVoiceChat / sendText 传递动态 ID
 */

import { request } from './request';
import type { SceneData } from '@/types';

/** 获取场景列表（后端动态生成 RoomId/UserId/TaskId） */
export async function getScenes(): Promise<{ scenes: SceneData[] }> {
  return request('/ark-h5/getScenes', { method: 'POST' });
}

/** 启动语音对话（传递动态 RoomId/UserId/TaskId）*/
export async function startVoiceChat(params: {
  SceneID: string;
  RoomId?: string;
  UserId?: string;
  TaskId?: string;
  SessionID?: number | string;
}) {
  return request('/ark-h5/proxy', {
    method: 'POST',
    params: { Action: 'StartVoiceChat', Version: '2024-12-01' },
    body: params,
  });
}

/** 停止语音对话（传递动态 RoomId/TaskId）*/
export async function stopVoiceChat(params: {
  SceneID: string;
  RoomId?: string;
  TaskId?: string;
}) {
  return request('/ark-h5/proxy', {
    method: 'POST',
    params: { Action: 'StopVoiceChat', Version: '2024-12-01' },
    body: params,
  });
}

/** 发送文本消息给 AI Agent（传递动态 RoomId/TaskId）*/
export async function sendText(
  text: string,
  roomId?: string,
  taskId?: string,
) {
  return request('/ark-h5/api/send_text', {
    method: 'POST',
    body: {
      text,
      room_id: roomId || 'ChatRoom01',
      task_id: taskId || 'ChatTask01',
    },
  });
}

/** 上传图片暂存并获取短 ID（双步走策略） */
export async function uploadImage(base64: string) {
  return request('/ark-h5/api/upload_image', {
    method: 'POST',
    body: { image_base64: base64 },
  });
}

/** 提交消息反馈（点赞/踩） */
export async function submitFeedback(params: {
  message_text: string;
  feedback: 'like' | 'dislike';
  room_id?: string;
  user_query?: string;
}) {
  return request('/ark-h5/api/feedback', {
    method: 'POST',
    body: params,
  });
}

/** 用户注册 */
export async function registerUser(phone: string, password: string) {
  return request('/ark-h5/api/auth/register', {
    method: 'POST',
    body: { phone, password },
  });
}

/** 用户登录 */
export async function loginUser(phone: string, password: string) {
  return request('/ark-h5/api/auth/login', {
    method: 'POST',
    body: { phone, password },
  });
}

/** 获取当前用户信息 */
export async function getUserInfo() {
  return request('/ark-h5/api/auth/me', { method: 'GET' });
}

/** 创建对话会话（进入聊天页时调用） */
export async function createChatSession(sceneId: string, roomId: string) {
  return request('/ark-h5/api/chat/sessions', {
    method: 'POST',
    body: { scene_id: sceneId, room_id: roomId },
  });
}

/** 保存一条消息 */
export async function saveChatMessage(params: {
  session_id: number;
  role: string;
  content: string;
  tokens_used?: number;
}) {
  return request('/ark-h5/api/chat/messages', {
    method: 'POST',
    body: params,
  });
}

/** 获取用户历史会话列表 */
export async function getChatSessions(page: number = 1, pageSize: number = 20) {
  return request(`/ark-h5/api/chat/sessions?page=${page}&page_size=${pageSize}`, {
    method: 'GET',
  });
}

/** 获取某会话的全部消息（支持分页） */
export async function getSessionMessages(sessionId: number, page: number = 1, pageSize: number = 50) {
  return request(`/ark-h5/api/chat/sessions/${sessionId}?page=${page}&page_size=${pageSize}`, {
    method: 'GET',
  });
}

/** 删除某个历史会话 */
export async function deleteChatSession(sessionId: number) {
  return request(`/ark-h5/api/chat/sessions/${sessionId}`, {
    method: 'DELETE',
  });
}

/** 结束会话（触发 CRM 线索分析） */
export async function endChatSession(sessionId: number) {
  return request(`/ark-h5/api/chat/sessions/${sessionId}/end`, {
    method: 'POST',
  });
}

// ====== 积分系统 API ======

export async function getPointsAccount() {
  return request('/ark-h5/api/points/account', { method: 'GET' });
}

export async function checkin() {
  return request('/ark-h5/api/points/checkin', { method: 'POST' });
}

export async function exchangePoints(count: number = 1) {
  return request('/ark-h5/api/points/exchange', {
    method: 'POST',
    body: { count },
  });
}

export async function getPointsTransactions(page: number = 1, pageSize: number = 20) {
  return request(`/ark-h5/api/points/transactions?page=${page}&page_size=${pageSize}`, {
    method: 'GET',
  });
}

export async function shareSession(sessionId: string | number) {
  return request(`/ark-h5/api/chat/sessions/${sessionId}/share`, {
    method: 'POST',
  });
}

export async function getSharedSession(token: string) {
  return request(`/ark-h5/api/shared/${token}`, {
    method: 'GET',
  });
}

// ====== 对话体验增强 API ======

/** 上报工具调用反馈（视频加载失败/点击/忽略等） */
export async function reportToolFeedback(params: {
  tool_name: string;
  tool_args: Record<string, any>;
  status: 'success' | 'failed' | 'clicked' | 'ignored';
  error_msg?: string;
}) {
  return request('/ark-h5/api/tool_feedback', {
    method: 'POST',
    body: params,
  });
}

/** 中断 AI 当前回答 */
export async function interruptAI(params: {
  room_id: string;
  task_id: string;
}) {
  return request('/ark-h5/api/interrupt', {
    method: 'POST',
    body: params,
  });
}

/** 轮询转人工客服消息（H5 端） */
export async function pollHandoff(): Promise<{
  status: 'message' | 'waiting' | 'inactive' | 'error';
  handoff_id?: number;
  messages?: Array<{ content: string; time: string }>;
}> {
  return request('/ark-h5/api/handoff/poll', { method: 'GET' });
}

const Apis = {
  getScenes,
  startVoiceChat,
  stopVoiceChat,
  sendText,
  uploadImage,
  submitFeedback,
  registerUser,
  loginUser,
  getUserInfo,
  createChatSession,
  saveChatMessage,
  getChatSessions,
  getSessionMessages,
  deleteChatSession,
  endChatSession,
  getPointsAccount,
  checkin,
  exchangePoints,
  getPointsTransactions,
  shareSession,
  getSharedSession,
  reportToolFeedback,
  interruptAI,
  pollHandoff,
};

export default Apis;
/**
 * 获取当前用户的偏好设置
 */
export async function getPreferences() {
  return request('/ark-h5/api/preferences', {
    method: 'GET',
  });
}

/**
 * 更新用户偏好设置（部分更新）
 */
export async function updatePreferences(data: {
  speed_ratio?: number;
  pitch_ratio?: number;
  volume_ratio?: number;
  voice_type?: string;
  show_subtitle?: boolean;
}) {
  return request('/ark-h5/api/preferences', {
    method: 'PUT',
    body: data,
  });
}

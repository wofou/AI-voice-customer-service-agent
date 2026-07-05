/**
 * 认证状态管理
 * 管理 JWT token、用户信息、游客对话轮次计数
 */

import { createSlice, PayloadAction } from '@reduxjs/toolkit';

/** 用户信息 */
interface UserInfo {
    id: number;
    phone: string;
    nickname: string;
    avatar_url?: string | null;
}

export interface AuthState {
    /** JWT Token */
    token: string | null;
    /** 用户信息 */
    user: UserInfo | null;
    /** 游客已对话轮次（用户问+AI答 = 1轮） */
    chatRounds: number;
    /** 免费上限 */
    maxFreeRounds: number;
    /** 是否显示登录引导 */
    isLoginGateVisible: boolean;
}

// 从 localStorage 恢复 token
const savedToken = localStorage.getItem('auth_token');
const savedUser = localStorage.getItem('auth_user');

const initialState: AuthState = {
    token: savedToken || null,
    user: savedUser ? JSON.parse(savedUser) : null,
    chatRounds: 0,
    maxFreeRounds: 5,
    isLoginGateVisible: false,
};

const authSlice = createSlice({
    name: 'auth',
    initialState,
    reducers: {
        /** 登录成功：保存 token 和用户信息 */
        setAuth(state, action: PayloadAction<{ token: string; user: UserInfo; maxFreeRounds?: number }>) {
            state.token = action.payload.token;
            state.user = action.payload.user;
            state.isLoginGateVisible = false;
            if (action.payload.maxFreeRounds) {
                state.maxFreeRounds = action.payload.maxFreeRounds;
            }
            // 持久化
            localStorage.setItem('auth_token', action.payload.token);
            localStorage.setItem('auth_user', JSON.stringify(action.payload.user));
        },

        /** 退出登录 */
        clearAuth(state) {
            state.token = null;
            state.user = null;
            localStorage.removeItem('auth_token');
            localStorage.removeItem('auth_user');
        },

        /** 游客对话轮次 +1 */
        incrementChatRound(state) {
            state.chatRounds += 1;
            // 检查是否达到上限
            if (!state.token && state.chatRounds >= state.maxFreeRounds) {
                state.isLoginGateVisible = true;
            }
        },

        /** 显示登录引导 */
        showLoginGate(state) {
            state.isLoginGateVisible = true;
        },

        /** 隐藏登录引导 */
        hideLoginGate(state) {
            state.isLoginGateVisible = false;
        },

        /** 设置免费轮次上限 */
        setMaxFreeRounds(state, action: PayloadAction<number>) {
            state.maxFreeRounds = action.payload;
        },

        /** 局部更新用户信息（修改昵称/头像后调用） */
        updateUser(state, action: PayloadAction<Partial<UserInfo>>) {
            if (state.user) {
                state.user = { ...state.user, ...action.payload };
                localStorage.setItem('auth_user', JSON.stringify(state.user));
            }
        },
    },
});

export const {
    setAuth,
    clearAuth,
    incrementChatRound,
    showLoginGate,
    hideLoginGate,
    setMaxFreeRounds,
    updateUser,
} = authSlice.actions;

export default authSlice.reducer;

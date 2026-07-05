/**
 * 会话超时 Hook
 *
 * 功能：用户长时间无操作时自动停止 Agent 并返回首页，节省火山引擎 API 资源。
 * 
 * 检测维度：
 *   - 用户触摸 / 点击 / 键盘输入 / 麦克风说话
 *   - AI 正在说话 / 思考也视为活跃
 *
 * 默认超时：5 分钟无操作
 */

import { useEffect, useRef, useCallback } from 'react';
import logger from '@/utils/logger';

interface UseSessionTimeoutOptions {
    /** 超时时长（毫秒），默认 5 分钟 */
    timeoutMs?: number;
    /** 超时回调 */
    onTimeout: () => void;
    /** 是否启用，默认 true */
    enabled?: boolean;
    /** AI 是否活跃（说话/思考中不算超时） */
    isAIActive?: boolean;
}

export function useSessionTimeout({
    timeoutMs = 5 * 60 * 1000,
    onTimeout,
    enabled = true,
    isAIActive = false,
}: UseSessionTimeoutOptions) {
    const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const onTimeoutRef = useRef(onTimeout);
    onTimeoutRef.current = onTimeout;

    /** 重置计时器 */
    const resetTimer = useCallback(() => {
        if (timerRef.current) {
            clearTimeout(timerRef.current);
        }
        if (!enabled) return;

        timerRef.current = setTimeout(() => {
            logger.info('[SessionTimeout] 用户超时无操作，自动断开');
            onTimeoutRef.current();
        }, timeoutMs);
    }, [timeoutMs, enabled]);

    useEffect(() => {
        if (!enabled) return;

        // 用户交互事件列表
        const events = ['touchstart', 'mousedown', 'keydown', 'scroll'];

        const handleActivity = () => resetTimer();

        events.forEach((event) => {
            document.addEventListener(event, handleActivity, { passive: true });
        });

        // 初始化计时器
        resetTimer();

        return () => {
            events.forEach((event) => {
                document.removeEventListener(event, handleActivity);
            });
            if (timerRef.current) {
                clearTimeout(timerRef.current);
            }
        };
    }, [enabled, resetTimer]);

    // AI 活跃时重置计时器
    useEffect(() => {
        if (isAIActive) {
            resetTimer();
        }
    }, [isAIActive, resetTimer]);

    return { resetTimer };
}

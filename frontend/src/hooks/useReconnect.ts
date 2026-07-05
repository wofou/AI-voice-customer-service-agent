/**
 * 网络断线重连 Hook
 *
 * 功能：
 *   - 监听浏览器 online/offline 事件
 *   - RTC 断线后自动重连（指数退避，最多 3 次）
 *   - 提供连接状态供 UI 展示
 */

import { useState, useEffect, useRef, useCallback } from 'react';
import logger from '@/utils/logger';

export type NetworkStatus = 'online' | 'offline' | 'reconnecting';

interface UseReconnectOptions {
    /** 最大重连次数，默认 3 */
    maxRetries?: number;
    /** 基础重连延迟（毫秒），默认 2000。实际延迟 = baseDelay * 2^retryCount */
    baseDelay?: number;
    /** 重连回调（执行实际的重连逻辑，返回 true 表示成功） */
    onReconnect: () => Promise<boolean>;
    /** 彻底断开回调（重连失败后执行） */
    onGiveUp?: () => void;
    /** 是否启用，默认 true */
    enabled?: boolean;
}

export function useReconnect({
    maxRetries = 3,
    baseDelay = 2000,
    onReconnect,
    onGiveUp,
    enabled = true,
}: UseReconnectOptions) {
    const [networkStatus, setNetworkStatus] = useState<NetworkStatus>(
        navigator.onLine ? 'online' : 'offline'
    );
    const retryCountRef = useRef(0);
    const retryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const onReconnectRef = useRef(onReconnect);
    onReconnectRef.current = onReconnect;

    /** 尝试重连 */
    const attemptReconnect = useCallback(async () => {
        if (retryCountRef.current >= maxRetries) {
            logger.error(`[Reconnect] 已达最大重连次数(${maxRetries})，放弃重连`);
            setNetworkStatus('offline');
            onGiveUp?.();
            return;
        }

        retryCountRef.current += 1;
        const delay = baseDelay * Math.pow(2, retryCountRef.current - 1);
        logger.info(`[Reconnect] 第 ${retryCountRef.current} 次重连，${delay / 1000}s 后执行...`);

        setNetworkStatus('reconnecting');

        retryTimerRef.current = setTimeout(async () => {
            try {
                const success = await onReconnectRef.current();
                if (success) {
                    logger.info('[Reconnect] 重连成功');
                    retryCountRef.current = 0;
                    setNetworkStatus('online');
                } else {
                    logger.warn('[Reconnect] 重连失败，继续尝试...');
                    attemptReconnect();
                }
            } catch (err) {
                logger.error('[Reconnect] 重连异常:', err);
                attemptReconnect();
            }
        }, delay);
    }, [maxRetries, baseDelay, onGiveUp]);

    useEffect(() => {
        if (!enabled) return;

        const handleOnline = () => {
            logger.info('[Network] 网络恢复');
            retryCountRef.current = 0;
            setNetworkStatus('online');
            // 网络恢复后自动尝试重连 RTC
            attemptReconnect();
        };

        const handleOffline = () => {
            logger.warn('[Network] 网络断开');
            setNetworkStatus('offline');
        };

        window.addEventListener('online', handleOnline);
        window.addEventListener('offline', handleOffline);

        return () => {
            window.removeEventListener('online', handleOnline);
            window.removeEventListener('offline', handleOffline);
            if (retryTimerRef.current) {
                clearTimeout(retryTimerRef.current);
            }
        };
    }, [enabled, attemptReconnect]);

    return {
        networkStatus,
        /** 手动触发重连 */
        reconnect: attemptReconnect,
        /** 是否正在重连 */
        isReconnecting: networkStatus === 'reconnecting',
        /** 是否离线 */
        isOffline: networkStatus === 'offline',
    };
}

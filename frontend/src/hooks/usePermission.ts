/**
 * 设备权限检测 Hook
 */

import { useState, useEffect } from 'react';
import { isSecureContext } from '@/utils';
import logger from '@/utils/logger';

export interface PermissionState {
  isSecure: boolean;
  hasMicPermission: boolean | null; // null = 未检测
  checking: boolean;
}

export function usePermission() {
  const [state, setState] = useState<PermissionState>({
    isSecure: false,
    hasMicPermission: null,
    checking: true,
  });

  useEffect(() => {
    const check = async () => {
      const secure = isSecureContext();
      if (!secure) {
        setState({ isSecure: false, hasMicPermission: false, checking: false });
        logger.warn('当前非安全上下文, 无法使用麦克风');
        return;
      }

      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        stream.getTracks().forEach((t) => t.stop());
        setState({ isSecure: true, hasMicPermission: true, checking: false });
      } catch {
        setState({ isSecure: true, hasMicPermission: false, checking: false });
        logger.warn('麦克风权限未授予');
      }
    };

    check();
  }, []);

  return state;
}

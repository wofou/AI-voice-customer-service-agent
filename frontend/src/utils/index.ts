/**
 * 格式化通话时长
 */
export function formatDuration(seconds: number): string {
  if (seconds < 0) return '00:00';
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

/**
 * 判断是否为移动端
 */
export function isMobile(): boolean {
  return /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i.test(
    navigator.userAgent
  );
}

/**
 * 检查是否为安全上下文 (HTTPS 或 localhost)
 */
export function isSecureContext(): boolean {
  return window.isSecureContext;
}

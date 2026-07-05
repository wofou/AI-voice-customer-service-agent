/**
 * 日志工具
 *
 * - 开发模式(DEV)：所有级别日志都输出
 * - 生产模式(PROD)：只输出 warn 和 error，debug/info 静默
 * - 可通过 URL 参数 ?debug=true 在生产环境临时开启全量日志
 */

const isDev = import.meta.env.DEV;

// 生产环境可通过 URL 参数临时开启调试日志
const urlParams = new URLSearchParams(window.location.search);
const forceDebug = urlParams.get('debug') === 'true';

/** 是否输出详细日志 */
const isVerbose = isDev || forceDebug;

const logger = {
  /** 调试日志 — 仅开发模式或 ?debug=true 时输出 */
  debug(...args: any[]) {
    if (isVerbose) {
      console.log('[DEBUG]', ...args);
    }
  },

  /** 信息日志 — 仅开发模式或 ?debug=true 时输出 */
  info(...args: any[]) {
    if (isVerbose) {
      console.log('[INFO]', ...args);
    }
  },

  /** 警告日志 — 始终输出 */
  warn(...args: any[]) {
    console.warn('[WARN]', ...args);
  },

  /** 错误日志 — 始终输出 */
  error(...args: any[]) {
    console.error('[ERROR]', ...args);
  },
};

export default logger;

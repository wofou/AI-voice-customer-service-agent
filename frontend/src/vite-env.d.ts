/// <reference types="vite/client" />
/// <reference types="vite-plugin-pwa/react" />
/// <reference types="vite-plugin-pwa/client" />

declare global {
  interface Window {
    /** 401 跳转登录页防抖标记 */
    __redirectingToLogin?: boolean;
  }
}

export {};

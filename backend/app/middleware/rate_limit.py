"""
限流中间件
基于 IP 的滑动窗口速率限制，防止 API 滥用
"""

import time
import logging
from collections import defaultdict
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    基于 IP 的滑动窗口限流中间件

    :param app: FastAPI 应用
    :param max_requests: 窗口期内允许的最大请求数
    :param window_seconds: 滑动窗口时长（秒）
    :param protected_paths: 需要限流的路径前缀列表（默认保护 /proxy 和 /api/）
    """

    def __init__(
        self,
        app,
        max_requests: int = 30,
        window_seconds: int = 60,
        protected_paths: list[str] | None = None,
    ):
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.protected_paths = protected_paths or ["/ark-h5/proxy", "/ark-h5/api/", "/proxy", "/api/"]
        # IP -> [timestamps]
        self._requests: dict[str, list[float]] = defaultdict(list)
        # 上次全局清理的时间戳
        self._last_global_cleanup: float = 0.0
        # 全局清理间隔（秒）
        self._global_cleanup_interval: float = 300.0
        # 最大跟踪 IP 数量
        self._max_tracked_ips: int = 10000

    def _get_client_ip(self, request: Request) -> str:
        """获取客户端真实 IP（支持反向代理）"""
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def _is_protected(self, path: str) -> bool:
        """检查请求路径是否需要限流"""
        return any(path.startswith(p) for p in self.protected_paths)

    def _cleanup_old_requests(self, ip: str, now: float):
        """清理过期的请求记录"""
        cutoff = now - self.window_seconds
        self._requests[ip] = [t for t in self._requests[ip] if t > cutoff]

    def _global_cleanup(self, now: float):
        """定期清理所有不活跃 IP 的记录，防止内存泄漏"""
        if now - self._last_global_cleanup < self._global_cleanup_interval:
            return
        self._last_global_cleanup = now
        cutoff = now - self.window_seconds
        # 删除所有已过期的 IP 记录
        stale_ips = [
            ip for ip, times in self._requests.items()
            if not times or times[-1] < cutoff
        ]
        for ip in stale_ips:
            del self._requests[ip]
        # 如果仍然超过上限，删除最久未活跃的 IP
        if len(self._requests) > self._max_tracked_ips:
            sorted_ips = sorted(
                self._requests.keys(),
                key=lambda ip: self._requests[ip][-1] if self._requests[ip] else 0,
            )
            for ip in sorted_ips[: len(self._requests) - self._max_tracked_ips]:
                del self._requests[ip]
        if stale_ips:
            logger.info(f"[限流] 全局清理: 移除 {len(stale_ips)} 个不活跃 IP, 当前跟踪 {len(self._requests)} 个 IP")

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path

        # 非保护路径直接放行
        if not self._is_protected(path):
            return await call_next(request)

        ip = self._get_client_ip(request)
        now = time.time()

        # 清理过期记录
        self._cleanup_old_requests(ip, now)

        # 定期全局清理不活跃 IP，防止内存泄漏
        self._global_cleanup(now)

        # 检查是否超出限制
        if len(self._requests[ip]) >= self.max_requests:
            logger.warning(f"[限流] IP={ip} 超出速率限制 ({self.max_requests}/{self.window_seconds}s)")
            return JSONResponse(
                status_code=429,
                content={
                    "error": "请求过于频繁，请稍后再试",
                    "retry_after": self.window_seconds,
                },
            )

        # 记录本次请求
        self._requests[ip].append(now)
        return await call_next(request)

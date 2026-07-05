"""
XSS 检测中间件

对所有 POST/PUT/PATCH 请求的 JSON body 进行 XSS 攻击向量检测。
检测到恶意 payload 时返回 400 错误，阻止请求到达业务逻辑。

注意：
  - 仅检测 Content-Type: application/json 的请求
  - GET 请求和文件上传不受影响
  - 回调接口（/api/chat_callback, /callback）白名单放行
"""

import json
import logging
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.services.sanitizer import check_xss_payload

logger = logging.getLogger(__name__)

# 白名单路径：这些路由接收的内容来自受信来源（如 RTC 回调），不做 XSS 检测
_WHITELIST_PATHS = {
    "/api/chat_callback",
    "/callback",
    "/health",
    "/v1/ping",
}


class XSSProtectionMiddleware(BaseHTTPMiddleware):
    """全局 XSS 请求检测中间件"""

    async def dispatch(self, request: Request, call_next):
        # 仅检测写操作（POST / PUT / PATCH）
        if request.method not in ("POST", "PUT", "PATCH"):
            return await call_next(request)

        # 白名单路径放行
        path = request.url.path
        # 移除应用前缀后匹配
        clean_path = path
        for prefix in ["/ark-h5"]:
            if path.startswith(prefix):
                clean_path = path[len(prefix):]
                break

        if clean_path in _WHITELIST_PATHS:
            return await call_next(request)

        # 仅检测 JSON 请求
        content_type = request.headers.get("content-type", "")
        if "application/json" not in content_type:
            return await call_next(request)

        # 读取 body 并检测
        try:
            body_bytes = await request.body()
            if body_bytes:
                body_text = body_bytes.decode("utf-8", errors="ignore")

                # 对整个 JSON 文本做 XSS 扫描
                if check_xss_payload(body_text):
                    client_ip = request.headers.get(
                        "X-Forwarded-For",
                        request.client.host if request.client else "unknown",
                    )
                    logger.warning(
                        f"[XSS] 拦截恶意请求: {request.method} {path} | IP={client_ip}"
                    )
                    return Response(
                        content=json.dumps(
                            {"success": False, "error": "请求包含不安全内容，已被拦截"},
                            ensure_ascii=False,
                        ),
                        status_code=400,
                        media_type="application/json",
                    )
        except Exception as e:
            # body 读取失败不阻断请求（可能是非 UTF-8 内容）
            logger.debug(f"[XSS] body 读取异常（忽略）: {e}")

        return await call_next(request)

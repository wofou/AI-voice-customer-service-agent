"""
JWT 鉴权中间件
保护所有业务 API 接口，白名单路由放行
"""

import logging
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.config import settings
from app.services.auth_service import auth_service

logger = logging.getLogger(__name__)

# 不需要认证的路径后缀列表（白名单）
PUBLIC_PATHS = [
    "/api/auth/register",      # 注册
    "/api/auth/login",         # 登录
    "/getScenes",              # 获取场景配置（游客也需要）
    "/api/chat_callback",      # 火山引擎 RTC 回调（服务端调用）
    "/proxy",                  # RTC 代理（Start/Stop VoiceChat，游客也需要）
    "/api/send_text",          # 文本发送（游客也需要）
    "/api/image_chat",         # 图片聊天（游客也需要）
    "/api/upload_image",       # 图片临时上传（双步走策略）
    "/api/feedback",           # 消息反馈
    "/health",                 # 健康检查
    "/v1/ping",                # veFaaS 探活
]

PUBLIC_PREFIXES = [
    "/api/shared/",            # 对话分享公开只读接口（/api/shared/{token}）
]


def _strip_app_prefix(path: str) -> str:
    """移除应用前缀后再做路由权限判断。"""
    app_prefix = settings.APP_PREFIX.rstrip("/")
    if app_prefix and path.startswith(f"{app_prefix}/"):
        return path[len(app_prefix):]
    return path


class JWTAuthMiddleware(BaseHTTPMiddleware):
    """
    JWT 鉴权中间件

    - 白名单路径直接放行
    - OPTIONS 预检请求放行
    - 其他路径必须携带 Authorization: Bearer <token>
    - 验证通过后将用户信息注入 request.state.user
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        clean_path = _strip_app_prefix(path)

        # OPTIONS 预检请求放行（CORS）
        if request.method == "OPTIONS":
            return await call_next(request)

        # 白名单路由放行
        if clean_path in PUBLIC_PATHS or any(
            clean_path.startswith(public_prefix)
            for public_prefix in PUBLIC_PREFIXES
        ):
            return await call_next(request)

        # 从请求头获取 token
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            logger.debug(f"[JWT] 未携带 Token: {request.method} {path}")
            return JSONResponse(
                status_code=401,
                content={"success": False, "error": "未登录，请先登录"},
            )

        token = auth_header[7:]
        payload = auth_service.verify_token(token)

        if not payload:
            logger.debug(f"[JWT] Token 无效或过期: {request.method} {path}")
            return JSONResponse(
                status_code=401,
                content={"success": False, "error": "登录已过期，请重新登录"},
            )

        # 将用户信息注入 request.state，后续路由可通过 request.state.user 访问
        request.state.user = {
            "id": int(payload["sub"]),
            "phone": payload.get("phone", ""),
        }

        return await call_next(request)

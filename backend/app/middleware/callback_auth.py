"""
回调鉴权中间件
验证 /api/chat_callback 请求来源是否为火山引擎 RTC 服务
"""

import hmac
import hashlib
import logging
import os
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

# 回调签名密钥（建议在 .env 中配置；未配置时跳过校验，方便开发调试）
CALLBACK_SECRET = os.getenv("CALLBACK_SECRET", "")


def verify_callback_signature(body: bytes, signature: str, secret: str) -> bool:
    """
    校验回调签名

    火山引擎回调通常在 Header 中携带签名（X-Signature / Authorization），
    使用 HMAC-SHA256 算法。具体 Header 名称请参照火山引擎 RTC 文档。
    """
    expected = hmac.new(
        secret.encode("utf-8"),
        body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


class CallbackAuthMiddleware(BaseHTTPMiddleware):
    """
    回调接口鉴权中间件

    - 仅对 /api/chat_callback 路径生效
    - 如果 CALLBACK_SECRET 未配置，跳过验证（开发模式）
    - 生产环境请务必配置 CALLBACK_SECRET
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path

        # 仅拦截回调接口（兼容带/不带前缀两种路径）
        if not path.endswith("/api/chat_callback"):
            return await call_next(request)

        # 未配置密钥 → 开发模式，跳过校验
        if not CALLBACK_SECRET:
            return await call_next(request)

        # 从请求头获取签名
        signature = request.headers.get("X-Signature", "")
        if not signature:
            signature = request.headers.get("Authorization", "")

        if not signature:
            logger.warning(f"[鉴权] 回调请求缺少签名 Header, IP={request.client.host}")
            return JSONResponse(
                status_code=403,
                content={"error": "未授权的回调请求"},
            )

        # 读取请求体并校验签名
        body = await request.body()
        if not verify_callback_signature(body, signature, CALLBACK_SECRET):
            logger.error(f"[鉴权] 回调签名校验失败, IP={request.client.host}")
            return JSONResponse(
                status_code=403,
                content={"error": "签名校验失败"},
            )

        return await call_next(request)

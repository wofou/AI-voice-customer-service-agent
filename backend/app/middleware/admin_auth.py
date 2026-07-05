"""
管理员鉴权中间件
保护 /api/admin/* 路由，仅允许 is_admin=True 的用户访问
"""

import logging
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.models.user import get_session, User
from sqlalchemy import select

logger = logging.getLogger(__name__)


class AdminAuthMiddleware(BaseHTTPMiddleware):
    """
    管理员权限中间件

    - 仅对路径包含 /api/admin/ 的请求生效
    - 依赖 JWTAuthMiddleware 先注入 request.state.user
    - 查询数据库确认 is_admin=True
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path

        # 非 admin / debug 路由直接放行
        if "/api/admin/" not in path and "/debug/" not in path:
            return await call_next(request)

        # 必须有已认证的用户（由 JWT 中间件注入）
        user_info = getattr(request.state, "user", None)
        if not user_info:
            return JSONResponse(
                status_code=401,
                content={"success": False, "error": "未登录"},
            )

        # 查询数据库确认管理员身份
        db_session = get_session()
        if db_session is None:
            return JSONResponse(
                status_code=500,
                content={"success": False, "error": "数据库不可用"},
            )

        async with db_session as db:
            result = await db.execute(
                select(User.is_admin).where(User.id == user_info["id"])
            )
            is_admin = result.scalar_one_or_none()

        if not is_admin:
            logger.warning(f"[Admin] 非管理员尝试访问: user_id={user_info['id']}, path={path}")
            return JSONResponse(
                status_code=403,
                content={"success": False, "error": "无管理员权限"},
            )

        return await call_next(request)

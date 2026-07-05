"""
公开分享路由（无需鉴权）
GET /api/shared/{token} — 凭分享令牌查看对话内容
"""

import logging
from fastapi import APIRouter
from starlette.responses import JSONResponse

from app.services.chat_service import chat_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/shared/{token}")
async def view_shared_session(token: str):
    """公开只读接口：凭分享令牌查看对话内容"""
    if not token or len(token) != 36:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "无效的分享链接"},
        )

    data = await chat_service.get_session_by_share_token(token)
    if not data:
        return JSONResponse(
            status_code=404,
            content={"success": False, "error": "分享链接不存在或已失效"},
        )

    return {"success": True, "data": data}

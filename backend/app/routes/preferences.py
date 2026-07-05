"""
用户偏好 API 路由
GET  /api/preferences — 获取当前用户的偏好配置
PUT  /api/preferences — 更新偏好配置（部分字段更新）
"""

import logging
from fastapi import APIRouter, Request

from app.models.schemas import PreferenceUpdate
from app.services.preference_service import preference_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/preferences")
async def get_preferences(request: Request):
    """获取用户偏好（需登录）"""
    user_info = getattr(request.state, "user", None)
    if not user_info:
        return {"success": False, "error": "未登录，请先登录"}

    prefs = await preference_service.get_preferences(user_info["id"])
    return {"success": True, "data": prefs}


@router.put("/api/preferences")
async def update_preferences(request: Request, body: PreferenceUpdate):
    """更新用户偏好（需登录，部分字段更新）"""
    user_info = getattr(request.state, "user", None)
    if not user_info:
        return {"success": False, "error": "未登录，请先登录"}

    # 仅提取非 None 的字段进行更新
    update_data = body.model_dump(exclude_none=True)
    if not update_data:
        return {"success": False, "error": "请至少提供一个要更新的字段"}

    result = await preference_service.update_preferences(user_info["id"], update_data)
    return result

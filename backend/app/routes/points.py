"""
积分系统 API 路由
GET  /api/points/account      — 积分账户信息 + 签到状态
POST /api/points/checkin       — 每日签到
POST /api/points/exchange      — 积分兑换对话次数
GET  /api/points/transactions  — 积分流水
"""

import logging
from fastapi import APIRouter, Request

from app.services.points_service import points_service

logger = logging.getLogger(__name__)

router = APIRouter()


def _get_user(request: Request) -> dict | None:
    """从请求中获取当前登录用户信息"""
    return getattr(request.state, "user", None)


@router.get("/api/points/account")
async def get_account(request: Request):
    """获取积分账户信息（含今日签到状态）"""
    user = _get_user(request)
    if not user:
        return {"success": False, "error": "请先登录"}

    data = await points_service.get_full_status(user["id"])
    return {"success": True, "data": data}


@router.post("/api/points/checkin")
async def checkin(request: Request):
    """每日签到"""
    user = _get_user(request)
    if not user:
        return {"success": False, "error": "请先登录"}

    result = await points_service.checkin(user["id"])
    return result


@router.post("/api/points/exchange")
async def exchange(request: Request):
    """积分兑换额外对话次数"""
    user = _get_user(request)
    if not user:
        return {"success": False, "error": "请先登录"}

    body = await request.json()
    count = body.get("count", 1)

    if not isinstance(count, int) or count < 1:
        return {"success": False, "error": "兑换次数不合法"}

    result = await points_service.exchange(user["id"], count)
    return result


@router.get("/api/points/transactions")
async def get_transactions(request: Request, page: int = 1, page_size: int = 20):
    """积分流水（分页）"""
    user = _get_user(request)
    if not user:
        return {"success": False, "error": "请先登录"}

    # 限制分页范围
    page = max(1, page)
    page_size = min(max(1, page_size), 50)

    data = await points_service.get_transactions(user["id"], page, page_size)
    return {"success": True, "data": data}

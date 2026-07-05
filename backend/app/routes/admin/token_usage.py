"""
Admin Token 用量统计路由
GET  /api/admin/token-usage/overview    — 总览（今日/本月/累计）
GET  /api/admin/token-usage/daily       — 按天趋势
GET  /api/admin/token-usage/users       — 按用户排行
"""

import logging
from fastapi import APIRouter, Query

from app.services.token_usage_service import token_usage_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/admin/token-usage/overview")
async def token_usage_overview():
    """Token 用量总览（今日 / 本月 / 累计）"""
    try:
        data = await token_usage_service.get_overview()
        return {"success": True, "data": data}
    except Exception as e:
        logger.error(f"[TokenUsage Admin] 总览查询失败: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/admin/token-usage/daily")
async def token_usage_daily(
    days: int = Query(30, ge=1, le=365, description="查询天数"),
):
    """按天统计 Token 用量趋势"""
    try:
        data = await token_usage_service.get_daily_stats(days=days)
        return {"success": True, "data": data}
    except Exception as e:
        logger.error(f"[TokenUsage Admin] 按天统计失败: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/admin/token-usage/users")
async def token_usage_by_user(
    days: int = Query(30, ge=1, le=365, description="统计天数"),
    limit: int = Query(50, ge=1, le=200, description="返回用户数量"),
):
    """按用户统计 Token 用量排行"""
    try:
        data = await token_usage_service.get_user_stats(days=days, limit=limit)
        return {"success": True, "data": data}
    except Exception as e:
        logger.error(f"[TokenUsage Admin] 用户排行查询失败: {e}")
        return {"success": False, "error": str(e)}

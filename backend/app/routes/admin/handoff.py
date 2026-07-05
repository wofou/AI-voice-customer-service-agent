"""
人工转接管理 — 管理后台路由
提供转接请求的查询、认领、解决、统计操作
"""

import logging
from fastapi import APIRouter, Query, Request
from typing import Optional

from app.services.handoff_service import handoff_service

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/admin/handoff/requests")
async def list_handoff_requests(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None, description="按状态筛选: pending / claimed / resolved / expired"),
    priority: Optional[str] = Query(None, description="按优先级筛选: normal / urgent"),
):
    """获取转接请求列表（分页，urgent 优先排序）"""
    try:
        result = await handoff_service.list_requests(
            status=status,
            priority=priority,
            page=page,
            page_size=page_size,
        )
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"[Handoff] list_requests 异常: {e}", exc_info=True)
        return {"success": False, "error": f"查询失败: {str(e)}"}


@router.get("/api/admin/handoff/requests/{request_id}")
async def get_handoff_detail(request_id: int):
    """获取单个请求详情 + 对话上下文"""
    data = await handoff_service.get_request_detail(request_id)
    if not data:
        return {"success": False, "error": "请求不存在"}
    return {"success": True, "data": data}


@router.put("/api/admin/handoff/requests/{request_id}/claim")
async def claim_handoff(request_id: int, request: Request):
    """
    客服认领请求（pending → claimed）。
    从 JWT 中提取当前用户 ID 作为认领人。
    """
    # 从 JWT 中间件注入的 state.user 字典获取当前用户 ID
    user_info = getattr(request.state, "user", None)
    agent_id = user_info.get("id") if user_info else None
    if not agent_id:
        return {"success": False, "error": "无法获取当前用户信息"}

    ok = await handoff_service.claim_request(request_id, agent_id)
    if not ok:
        return {"success": False, "error": "请求不存在或已被其他人认领"}

    return {"success": True, "message": "认领成功"}


@router.put("/api/admin/handoff/requests/{request_id}/resolve")
async def resolve_handoff(
    request_id: int,
    note: Optional[str] = Query(None, description="处理备注"),
):
    """标记请求已解决（claimed → resolved）"""
    ok = await handoff_service.resolve_request(request_id, note)
    if not ok:
        return {"success": False, "error": "请求不存在或状态不允许（需先认领）"}

    return {"success": True, "message": "已标记解决"}


@router.get("/api/admin/handoff/stats")
async def get_handoff_stats():
    """获取今日转接统计数据"""
    stats = await handoff_service.get_stats()
    return {"success": True, "data": stats}


@router.get("/api/admin/handoff/requests/{request_id}/messages")
async def get_handoff_messages(
    request_id: int,
    after_id: int = Query(0, ge=0, description="只返回 id > after_id 的消息（增量拉取）"),
):
    """获取聊天消息历史（支持增量轮询）"""
    messages = await handoff_service.get_messages(request_id, after_id=after_id)
    return {"success": True, "data": messages}


@router.post("/api/admin/handoff/requests/{request_id}/messages")
async def send_handoff_message(
    request_id: int,
    request: Request,
):
    """管理员发送消息"""
    try:
        body = await request.json()
    except Exception:
        return {"success": False, "error": "请求体解析失败"}

    content = body.get("content", "").strip()
    if not content:
        return {"success": False, "error": "消息内容不能为空"}

    msg = await handoff_service.send_message(
        handoff_id=request_id,
        sender_role="agent",
        content=content,
    )
    if not msg:
        return {"success": False, "error": "发送失败"}

    return {"success": True, "data": msg}

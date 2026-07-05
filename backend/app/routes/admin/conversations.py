"""
Admin — 对话记录 API
GET /api/admin/conversations              — 会话列表（分页 + 按用户筛选）
GET /api/admin/conversations/{session_id} — 会话消息详情
"""

import logging
from fastapi import APIRouter, Query

from sqlalchemy import select, func, desc
from app.models.user import get_session, User
from app.models.chat import ChatSession
from app.services.chat_service import chat_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/admin/conversations")
async def list_conversations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user_id: int = Query(None, description="按用户ID过滤"),
):
    """对话会话列表"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        base_query = select(ChatSession)
        count_query = select(func.count(ChatSession.id))

        if user_id is not None:
            base_query = base_query.where(ChatSession.user_id == user_id)
            count_query = count_query.where(ChatSession.user_id == user_id)

        total = (await db.execute(count_query)).scalar() or 0

        result = await db.execute(
            base_query
            .order_by(desc(ChatSession.started_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        sessions = result.scalars().all()

        # 批量查用户信息
        user_ids = list({s.user_id for s in sessions if s.user_id})
        user_map = {}
        if user_ids:
            user_result = await db.execute(
                select(User.id, User.phone, User.nickname).where(User.id.in_(user_ids))
            )
            for uid, phone, nickname in user_result.fetchall():
                user_map[uid] = {"phone": phone, "nickname": nickname}

        return {
            "success": True,
            "data": {
                "items": [
                    {
                        "id": s.id,
                        "user_id": s.user_id,
                        "user": user_map.get(s.user_id),
                        "scene_id": s.scene_id,
                        "room_id": s.room_id,
                        "started_at": s.started_at.isoformat() if s.started_at else None,
                        "ended_at": s.ended_at.isoformat() if s.ended_at else None,
                        "message_count": s.message_count,
                    }
                    for s in sessions
                ],
                "total": total,
                "page": page,
                "page_size": page_size,
            },
        }


@router.get("/api/admin/conversations/{session_id}")
async def get_conversation(session_id: int):
    """获取会话的完整消息列表"""
    messages = await chat_service.get_session_messages(session_id)
    return {
        "success": True,
        "data": {
            "session_id": session_id,
            "messages": messages,
        },
    }

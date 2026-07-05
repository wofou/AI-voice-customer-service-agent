"""
Admin — 数据看板 API
GET /api/admin/dashboard — 汇总统计数据（含7天趋势、活跃排行、反馈统计）
"""

import logging
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter

from sqlalchemy import select, func, cast, Date, desc
from app.models.user import get_session, User
from app.models.chat import ChatSession, ChatMessage
from app.services.chat_service import chat_service
from app.services.feedback_service import feedback_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/admin/dashboard")
async def dashboard():
    """数据看板 — 聚合统计（核心指标 + 7日趋势 + 活跃排行 + 反馈汇总）"""
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = now - timedelta(days=7)

    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        # ====== 1. 核心用户指标 ======
        total_users = (await db.execute(select(func.count(User.id)))).scalar() or 0
        today_users = (await db.execute(
            select(func.count(User.id)).where(User.created_at >= today_start)
        )).scalar() or 0
        active_users = (await db.execute(
            select(func.count(User.id)).where(User.last_login >= week_ago)
        )).scalar() or 0
        banned_users = (await db.execute(
            select(func.count(User.id)).where(User.status == "banned")
        )).scalar() or 0

        # ====== 2. 近7天对话量趋势 ======
        # 按日期分组统计会话数
        session_trend_rows = (await db.execute(
            select(
                cast(ChatSession.started_at, Date).label("date"),
                func.count(ChatSession.id).label("sessions"),
            )
            .where(ChatSession.started_at >= week_ago)
            .group_by(cast(ChatSession.started_at, Date))
            .order_by(cast(ChatSession.started_at, Date))
        )).all()

        # 按日期分组统计消息数
        message_trend_rows = (await db.execute(
            select(
                cast(ChatMessage.created_at, Date).label("date"),
                func.count(ChatMessage.id).label("messages"),
            )
            .where(ChatMessage.created_at >= week_ago)
            .group_by(cast(ChatMessage.created_at, Date))
            .order_by(cast(ChatMessage.created_at, Date))
        )).all()

        # 补全7天数据（没有数据的日期填0）
        session_map = {str(row.date): row.sessions for row in session_trend_rows}
        message_map = {str(row.date): row.messages for row in message_trend_rows}

        daily_trend = []
        for i in range(7):
            day = (now - timedelta(days=6 - i)).strftime("%Y-%m-%d")
            daily_trend.append({
                "date": day,
                "sessions": session_map.get(day, 0),
                "messages": message_map.get(day, 0),
            })

        # ====== 3. 活跃用户排行榜 TOP 10 ======
        top_users_rows = (await db.execute(
            select(
                ChatSession.user_id,
                func.count(ChatSession.id).label("session_count"),
                func.sum(ChatSession.message_count).label("message_count"),
            )
            .where(ChatSession.user_id.isnot(None))  # 排除游客
            .group_by(ChatSession.user_id)
            .order_by(desc("session_count"))
            .limit(10)
        )).all()

        # 批量查询用户信息
        user_ids = [row.user_id for row in top_users_rows]
        users_map = {}
        if user_ids:
            users_result = await db.execute(
                select(User).where(User.id.in_(user_ids))
            )
            for u in users_result.scalars().all():
                users_map[u.id] = {
                    "nickname": u.nickname,
                    "phone": u.phone,
                    "last_login": u.last_login.isoformat() if u.last_login else None,
                }

        top_active_users = []
        for rank, row in enumerate(top_users_rows, 1):
            user_info = users_map.get(row.user_id, {})
            top_active_users.append({
                "rank": rank,
                "user_id": row.user_id,
                "nickname": user_info.get("nickname", "未知用户"),
                "phone": user_info.get("phone", ""),
                "session_count": row.session_count or 0,
                "message_count": row.message_count or 0,
                "last_login": user_info.get("last_login"),
            })

    # ====== 4. 对话汇总 ======
    total_sessions = await chat_service.count_sessions()
    today_sessions = await chat_service.count_sessions(since=today_start)
    total_messages = await chat_service.count_messages()
    today_messages = await chat_service.count_messages(since=today_start)

    # ====== 5. 反馈统计 ======
    fb_stats = feedback_service.get_stats()
    satisfaction_rate = round(fb_stats["like"] / fb_stats["total"] * 100, 1) if fb_stats["total"] > 0 else 0

    return {
        "success": True,
        "data": {
            "users": {
                "total": total_users,
                "today_new": today_users,
                "weekly_active": active_users,
                "banned": banned_users,
            },
            "conversations": {
                "total_sessions": total_sessions,
                "today_sessions": today_sessions,
                "total_messages": total_messages,
                "today_messages": today_messages,
            },
            "daily_trend": daily_trend,
            "top_active_users": top_active_users,
            "feedback": {
                "total": fb_stats["total"],
                "like": fb_stats["like"],
                "dislike": fb_stats["dislike"],
                "satisfaction_rate": satisfaction_rate,
            },
        },
    }

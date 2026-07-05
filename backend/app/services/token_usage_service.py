"""
Token 用量统计服务
提供用量记录和多维度聚合查询功能
"""

import logging
from datetime import datetime, timezone, date, timedelta
from typing import Optional

from sqlalchemy import select, func, and_, case, cast, Date as SADate

from app.models.user import get_session
from app.models.token_usage import TokenUsage

logger = logging.getLogger(__name__)


class TokenUsageService:
    """Token 用量统计服务"""

    async def record_usage(
        self,
        user_id: Optional[int],
        prompt_tokens: int,
        completion_tokens: int,
        scene_id: str = "default",
    ) -> None:
        """
        记录一次 LLM 调用的 Token 用量（按用户+日期 upsert）

        :param user_id: 用户ID（游客为 None）
        :param prompt_tokens: 输入 Token 数
        :param completion_tokens: 输出 Token 数
        :param scene_id: 场景标识
        """
        db_session = get_session()
        if db_session is None:
            return

        total_tokens = prompt_tokens + completion_tokens
        today = date.today()

        try:
            async with db_session as db:
                # 查找今天该用户的记录
                result = await db.execute(
                    select(TokenUsage).where(
                        and_(
                            TokenUsage.user_id == user_id,
                            TokenUsage.usage_date == today,
                            TokenUsage.scene_id == scene_id,
                        )
                    )
                )
                existing = result.scalar_one_or_none()

                if existing:
                    # 累加更新
                    existing.prompt_tokens += prompt_tokens
                    existing.completion_tokens += completion_tokens
                    existing.total_tokens += total_tokens
                    existing.request_count += 1
                    existing.updated_at = datetime.now(timezone.utc)
                else:
                    # 新建记录
                    record = TokenUsage(
                        user_id=user_id,
                        usage_date=today,
                        scene_id=scene_id,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        request_count=1,
                    )
                    db.add(record)

                await db.commit()
                logger.debug(
                    f"[TokenUsage] 记录: user={user_id}, date={today}, "
                    f"+prompt={prompt_tokens}, +completion={completion_tokens}"
                )
        except Exception as e:
            logger.error(f"[TokenUsage] 记录失败: {e}")

    # ========== 查询方法 ==========

    async def get_daily_stats(self, days: int = 30) -> list[dict]:
        """
        按天聚合统计（最近 N 天趋势）

        :param days: 查询天数
        :return: [{"date": "2026-03-10", "total_tokens": 12345, "request_count": 100, ...}]
        """
        db_session = get_session()
        if db_session is None:
            return []

        since = date.today() - timedelta(days=days)

        async with db_session as db:
            result = await db.execute(
                select(
                    TokenUsage.usage_date,
                    func.sum(TokenUsage.prompt_tokens).label("prompt_tokens"),
                    func.sum(TokenUsage.completion_tokens).label("completion_tokens"),
                    func.sum(TokenUsage.total_tokens).label("total_tokens"),
                    func.sum(TokenUsage.request_count).label("request_count"),
                    func.count(func.distinct(TokenUsage.user_id)).label("user_count"),
                )
                .where(TokenUsage.usage_date >= since)
                .group_by(TokenUsage.usage_date)
                .order_by(TokenUsage.usage_date.desc())
            )
            rows = result.all()

            return [
                {
                    "date": str(row.usage_date),
                    "prompt_tokens": row.prompt_tokens or 0,
                    "completion_tokens": row.completion_tokens or 0,
                    "total_tokens": row.total_tokens or 0,
                    "request_count": row.request_count or 0,
                    "user_count": row.user_count or 0,
                }
                for row in rows
            ]

    async def get_user_stats(self, days: int = 30, limit: int = 50) -> list[dict]:
        """
        按用户聚合统计（Token 消耗排行）

        :param days: 统计天数
        :param limit: 返回用户数量上限
        :return: [{"user_id": 1, "total_tokens": ..., "request_count": ...}]
        """
        db_session = get_session()
        if db_session is None:
            return []

        since = date.today() - timedelta(days=days)

        async with db_session as db:
            # 联表查询用户信息
            from app.models.user import User

            result = await db.execute(
                select(
                    TokenUsage.user_id,
                    func.sum(TokenUsage.prompt_tokens).label("prompt_tokens"),
                    func.sum(TokenUsage.completion_tokens).label("completion_tokens"),
                    func.sum(TokenUsage.total_tokens).label("total_tokens"),
                    func.sum(TokenUsage.request_count).label("request_count"),
                    func.min(TokenUsage.usage_date).label("first_date"),
                    func.max(TokenUsage.usage_date).label("last_date"),
                )
                .where(TokenUsage.usage_date >= since)
                .group_by(TokenUsage.user_id)
                .order_by(func.sum(TokenUsage.total_tokens).desc())
                .limit(limit)
            )
            rows = result.all()

            # 批量查用户名
            user_ids = [r.user_id for r in rows if r.user_id]
            user_map = {}
            if user_ids:
                user_result = await db.execute(
                    select(User.id, User.phone, User.nickname)
                    .where(User.id.in_(user_ids))
                )
                for u in user_result.all():
                    user_map[u.id] = u.nickname or u.phone or str(u.id)

            return [
                {
                    "user_id": row.user_id,
                    "user_name": user_map.get(row.user_id, "游客"),
                    "prompt_tokens": row.prompt_tokens or 0,
                    "completion_tokens": row.completion_tokens or 0,
                    "total_tokens": row.total_tokens or 0,
                    "request_count": row.request_count or 0,
                    "first_date": str(row.first_date) if row.first_date else None,
                    "last_date": str(row.last_date) if row.last_date else None,
                }
                for row in rows
            ]

    async def get_overview(self) -> dict:
        """
        总览统计（今日 + 本月 + 累计）
        """
        db_session = get_session()
        if db_session is None:
            return {}

        today = date.today()
        month_start = today.replace(day=1)

        async with db_session as db:
            # 构建统一查询
            result = await db.execute(
                select(
                    # 今日
                    func.sum(
                        case((TokenUsage.usage_date == today, TokenUsage.total_tokens), else_=0)
                    ).label("today_tokens"),
                    func.sum(
                        case((TokenUsage.usage_date == today, TokenUsage.request_count), else_=0)
                    ).label("today_requests"),
                    # 本月
                    func.sum(
                        case((TokenUsage.usage_date >= month_start, TokenUsage.total_tokens), else_=0)
                    ).label("month_tokens"),
                    func.sum(
                        case((TokenUsage.usage_date >= month_start, TokenUsage.request_count), else_=0)
                    ).label("month_requests"),
                    # 累计
                    func.sum(TokenUsage.total_tokens).label("all_tokens"),
                    func.sum(TokenUsage.request_count).label("all_requests"),
                )
            )
            row = result.one()

            return {
                "today": {
                    "total_tokens": row.today_tokens or 0,
                    "request_count": row.today_requests or 0,
                },
                "month": {
                    "total_tokens": row.month_tokens or 0,
                    "request_count": row.month_requests or 0,
                },
                "all_time": {
                    "total_tokens": row.all_tokens or 0,
                    "request_count": row.all_requests or 0,
                },
            }


# 单例
token_usage_service = TokenUsageService()

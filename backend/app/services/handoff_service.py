"""
人工转接服务
负责：创建转接请求、状态流转（认领/解决）、统计查询。
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

from sqlalchemy import select, func, desc, and_, case

from app.models.user import get_session
from app.models.handoff import HandoffRequest
from app.models.handoff_message import HandoffMessage

logger = logging.getLogger(__name__)


class HandoffService:
    """人工转接请求管理 — CRUD + 状态机 + 统计"""

    async def create_request(
        self,
        session_id: int,
        user_id: Optional[int] = None,
        reason: str = "用户主动要求",
        priority: str = "normal",
        room_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> Optional[int]:
        """
        创建一条转接请求。

        :param session_id: 会话 ID（用于查看对话上下文）
        :param user_id: 用户 ID
        :param reason: 转接原因
        :param priority: normal / urgent
        :param room_id: RTC 房间 ID（用于 callback 拦截）
        :param task_id: RTC 任务 ID
        :return: 请求 ID
        """
        db_session = get_session()
        if db_session is None:
            logger.warning("[Handoff] 数据库不可用，跳过转接请求创建")
            return None

        if priority not in ("normal", "urgent"):
            priority = "normal"

        async with db_session as db:
            request = HandoffRequest(
                session_id=session_id,
                user_id=user_id,
                reason=reason,
                priority=priority,
                status="pending",
                room_id=room_id,
                task_id=task_id,
            )
            db.add(request)
            await db.commit()
            await db.refresh(request)

            logger.info(
                f"[Handoff] ✅ 转接请求已创建: id={request.id}, "
                f"session={session_id}, room={room_id}, priority={priority}, reason={reason[:50]}"
            )
            return request.id

    async def list_requests(
        self,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """
        分页查询转接请求列表。

        :return: {"items": [...], "total": N, "page": N, "page_size": N}
        """
        db_session = get_session()
        if db_session is None:
            return {"items": [], "total": 0, "page": page, "page_size": page_size}

        async with db_session as db:
            base_q = select(HandoffRequest)
            count_q = select(func.count(HandoffRequest.id))

            if status:
                base_q = base_q.where(HandoffRequest.status == status)
                count_q = count_q.where(HandoffRequest.status == status)
            if priority:
                base_q = base_q.where(HandoffRequest.priority == priority)
                count_q = count_q.where(HandoffRequest.priority == priority)

            total = (await db.execute(count_q)).scalar() or 0

            # 排序：urgent 优先，然后按创建时间倒序
            result = await db.execute(
                base_q
                .order_by(
                    # urgent 排前面（使用 case 兼容所有数据库）
                    case(
                        (HandoffRequest.priority == "urgent", 0),
                        else_=1,
                    ),
                    desc(HandoffRequest.created_at),
                )
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            items = result.scalars().all()

            return {
                "items": [self._to_dict(r) for r in items],
                "total": total,
                "page": page,
                "page_size": page_size,
            }

    async def get_request_detail(self, request_id: int) -> Optional[dict]:
        """
        获取单个请求详情，包含对话上下文。
        """
        from app.models.chat import ChatSession, ChatMessage

        db_session = get_session()
        if db_session is None:
            return None

        async with db_session as db:
            # 查请求
            result = await db.execute(
                select(HandoffRequest).where(HandoffRequest.id == request_id)
            )
            req = result.scalar_one_or_none()
            if not req:
                return None

            data = self._to_dict(req)

            # 拉取对话上下文
            msg_result = await db.execute(
                select(ChatMessage)
                .where(ChatMessage.session_id == req.session_id)
                .order_by(ChatMessage.created_at.asc())
                .limit(50)
            )
            messages = msg_result.scalars().all()
            data["conversation"] = [
                {
                    "role": m.role,
                    "content": m.content[:500],
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
                for m in messages
            ]

            # 用户信息
            if req.user_id:
                from app.models.user import User
                user_result = await db.execute(
                    select(User).where(User.id == req.user_id)
                )
                user = user_result.scalar_one_or_none()
                if user:
                    data["user_info"] = {
                        "id": user.id,
                        "nickname": getattr(user, "nickname", None) or getattr(user, "name", None),
                        "phone": getattr(user, "phone", None),
                    }

            return data

    async def claim_request(self, request_id: int, agent_id: int) -> bool:
        """
        客服认领请求：pending → claimed

        :param request_id: 请求 ID
        :param agent_id: 客服人员的 user ID
        :return: 是否成功
        """
        db_session = get_session()
        if db_session is None:
            return False

        async with db_session as db:
            result = await db.execute(
                select(HandoffRequest).where(
                    and_(
                        HandoffRequest.id == request_id,
                        HandoffRequest.status == "pending",
                    )
                )
            )
            req = result.scalar_one_or_none()
            if not req:
                return False

            req.status = "claimed"
            req.claimed_by = agent_id
            req.claimed_at = datetime.now(timezone.utc)
            await db.commit()

            logger.info(f"[Handoff] 请求已认领: id={request_id}, agent={agent_id}")
            return True

    async def resolve_request(self, request_id: int, note: Optional[str] = None) -> bool:
        """
        标记请求已解决：claimed → resolved

        :param request_id: 请求 ID
        :param note: 处理备注
        :return: 是否成功
        """
        db_session = get_session()
        if db_session is None:
            return False

        async with db_session as db:
            result = await db.execute(
                select(HandoffRequest).where(
                    and_(
                        HandoffRequest.id == request_id,
                        HandoffRequest.status == "claimed",
                    )
                )
            )
            req = result.scalar_one_or_none()
            if not req:
                return False

            req.status = "resolved"
            req.resolved_at = datetime.now(timezone.utc)
            if note:
                req.note = note
            await db.commit()

            logger.info(f"[Handoff] 请求已解决: id={request_id}")
            return True

    async def get_stats(self) -> dict:
        """
        获取转接统计数据（今日维度）。
        """
        db_session = get_session()
        if db_session is None:
            return {"today_pending": 0, "today_claimed": 0, "today_resolved": 0, "avg_response_minutes": 0}

        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

        async with db_session as db:
            # 今日各状态计数
            for_today = HandoffRequest.created_at >= today_start

            pending = (await db.execute(
                select(func.count(HandoffRequest.id)).where(
                    and_(for_today, HandoffRequest.status == "pending")
                )
            )).scalar() or 0

            claimed = (await db.execute(
                select(func.count(HandoffRequest.id)).where(
                    and_(for_today, HandoffRequest.status == "claimed")
                )
            )).scalar() or 0

            resolved = (await db.execute(
                select(func.count(HandoffRequest.id)).where(
                    and_(for_today, HandoffRequest.status == "resolved")
                )
            )).scalar() or 0

            # 平均响应时间（从 created_at 到 claimed_at）
            avg_resp = (await db.execute(
                select(
                    func.avg(
                        func.extract("epoch", HandoffRequest.claimed_at)
                        - func.extract("epoch", HandoffRequest.created_at)
                    )
                ).where(
                    and_(for_today, HandoffRequest.claimed_at.isnot(None))
                )
            )).scalar()

            avg_minutes = round(avg_resp / 60, 1) if avg_resp else 0

            # 总计
            total_all = (await db.execute(
                select(func.count(HandoffRequest.id))
            )).scalar() or 0

            return {
                "today_pending": pending,
                "today_claimed": claimed,
                "today_resolved": resolved,
                "today_total": pending + claimed + resolved,
                "avg_response_minutes": avg_minutes,
                "total_all": total_all,
            }

    # ========================
    # 实时聊天消息管理
    # ========================

    async def send_message(
        self, handoff_id: int, sender_role: str, content: str,
    ) -> Optional[dict]:
        """
        保存一条聊天消息。

        :param handoff_id: 转接请求 ID
        :param sender_role: "user" / "agent"
        :param content: 消息文本
        :return: 消息 dict 或 None
        """
        db_session = get_session()
        if db_session is None:
            return None

        async with db_session as db:
            msg = HandoffMessage(
                handoff_id=handoff_id,
                sender_role=sender_role,
                content=content,
                is_read=False,
            )
            db.add(msg)
            await db.commit()
            await db.refresh(msg)

            logger.info(
                f"[Handoff] 💬 消息已保存: handoff={handoff_id}, "
                f"role={sender_role}, len={len(content)}"
            )
            return self._msg_to_dict(msg)

    async def get_messages(
        self, handoff_id: int, after_id: int = 0,
    ) -> list[dict]:
        """
        获取聊天历史（支持增量拉取）。

        :param handoff_id: 转接请求 ID
        :param after_id: 只返回 id > after_id 的消息（用于轮询增量）
        :return: 消息列表
        """
        db_session = get_session()
        if db_session is None:
            return []

        async with db_session as db:
            stmt = (
                select(HandoffMessage)
                .where(HandoffMessage.handoff_id == handoff_id)
            )
            if after_id > 0:
                stmt = stmt.where(HandoffMessage.id > after_id)
            stmt = stmt.order_by(HandoffMessage.created_at.asc())

            result = await db.execute(stmt)
            messages = result.scalars().all()
            return [self._msg_to_dict(m) for m in messages]

    async def get_unread_agent_messages(self, handoff_id: int) -> list[dict]:
        """
        获取未推送给用户的管理员消息。

        :return: 未读的 agent 消息列表
        """
        db_session = get_session()
        if db_session is None:
            return []

        async with db_session as db:
            result = await db.execute(
                select(HandoffMessage).where(
                    and_(
                        HandoffMessage.handoff_id == handoff_id,
                        HandoffMessage.sender_role == "agent",
                        HandoffMessage.is_read == False,
                    )
                ).order_by(HandoffMessage.created_at.asc())
            )
            messages = result.scalars().all()
            return [self._msg_to_dict(m) for m in messages]

    async def mark_messages_read(self, handoff_id: int) -> int:
        """
        标记管理员消息已推送给用户。

        :return: 标记数量
        """
        from sqlalchemy import update

        db_session = get_session()
        if db_session is None:
            return 0

        async with db_session as db:
            result = await db.execute(
                update(HandoffMessage)
                .where(
                    and_(
                        HandoffMessage.handoff_id == handoff_id,
                        HandoffMessage.sender_role == "agent",
                        HandoffMessage.is_read == False,
                    )
                )
                .values(is_read=True)
            )
            await db.commit()
            count = result.rowcount
            if count:
                logger.info(f"[Handoff] 已标记 {count} 条消息为已读: handoff={handoff_id}")
            return count

    async def get_active_handoff_by_room(self, room_id: str) -> Optional[dict]:
        """
        通过 room_id 查找活跃的转接请求（pending 或 claimed 状态）。

        :return: 请求 dict 或 None
        """
        db_session = get_session()
        if db_session is None:
            return None

        async with db_session as db:
            result = await db.execute(
                select(HandoffRequest).where(
                    and_(
                        HandoffRequest.room_id == room_id,
                        HandoffRequest.status.in_(["pending", "claimed"]),
                    )
                ).order_by(desc(HandoffRequest.created_at)).limit(1)
            )
            req = result.scalar_one_or_none()
            if req:
                return self._to_dict(req)
            return None

    async def get_active_handoff_by_user(self, user_id: int) -> Optional[dict]:
        """
        通过 user_id 查找活跃的转接请求（pending 或 claimed 状态）。
        用于 callback 拦截：RTC callback 只能拿到 user_id。

        :return: 请求 dict 或 None
        """
        db_session = get_session()
        if db_session is None:
            return None

        async with db_session as db:
            result = await db.execute(
                select(HandoffRequest).where(
                    and_(
                        HandoffRequest.user_id == user_id,
                        HandoffRequest.status.in_(["pending", "claimed"]),
                    )
                ).order_by(desc(HandoffRequest.created_at)).limit(1)
            )
            req = result.scalar_one_or_none()
            if req:
                return self._to_dict(req)
            return None

    @staticmethod
    def _to_dict(req: HandoffRequest) -> dict:
        """ORM → dict"""
        return {
            "id": req.id,
            "session_id": req.session_id,
            "user_id": req.user_id,
            "reason": req.reason,
            "priority": req.priority,
            "status": req.status,
            "claimed_by": req.claimed_by,
            "claimed_at": req.claimed_at.isoformat() if req.claimed_at else None,
            "resolved_at": req.resolved_at.isoformat() if req.resolved_at else None,
            "room_id": req.room_id,
            "task_id": req.task_id,
            "note": req.note,
            "created_at": req.created_at.isoformat() if req.created_at else None,
        }

    @staticmethod
    def _msg_to_dict(msg: HandoffMessage) -> dict:
        """HandoffMessage ORM → dict"""
        return {
            "id": msg.id,
            "handoff_id": msg.handoff_id,
            "sender_role": msg.sender_role,
            "content": msg.content,
            "is_read": msg.is_read,
            "created_at": msg.created_at.isoformat() if msg.created_at else None,
        }


# 单例
handoff_service = HandoffService()

"""
对话服务
管理会话创建、消息入库、历史查询
"""

import logging
from datetime import datetime, timezone

from sqlalchemy import select, func, desc

from app.models.user import get_session
from app.models.chat import ChatSession, ChatMessage

logger = logging.getLogger(__name__)


class ChatService:
    """对话持久化服务"""

    async def create_session(self, user_id: int | None, scene_id: str = None, room_id: str = None) -> int | None:
        """创建新会话，返回 session_id"""
        db_session = get_session()
        if db_session is None:
            return None

        async with db_session as db:
            session = ChatSession(
                user_id=user_id,
                scene_id=scene_id,
                room_id=room_id,
            )
            db.add(session)
            await db.commit()
            await db.refresh(session)
            logger.info(f"[Chat] 新会话: id={session.id}, user={user_id}, room={room_id}")
            return session.id

    async def save_message(self, session_id: int, role: str, content: str, tokens_used: int = 0) -> int | None:
        """保存一条消息，返回 message_id"""
        db_session = get_session()
        if db_session is None:
            return None

        async with db_session as db:
            msg = ChatMessage(
                session_id=session_id,
                role=role,
                content=content,
                tokens_used=tokens_used,
            )
            db.add(msg)

            # 更新会话消息计数
            result = await db.execute(
                select(ChatSession).where(ChatSession.id == session_id)
            )
            chat_session = result.scalar_one_or_none()
            if chat_session:
                chat_session.message_count = (chat_session.message_count or 0) + 1

            await db.commit()
            await db.refresh(msg)
            return msg.id

    async def end_session(self, session_id: int, source: str = "rtc"):
        """结束会话，并异步触发 CRM 线索分析"""
        db_session = get_session()
        if db_session is None:
            return

        user_id = None  # 用于传给 CRM 事件服务

        async with db_session as db:
            result = await db.execute(
                select(ChatSession).where(ChatSession.id == session_id)
            )
            chat_session = result.scalar_one_or_none()
            if chat_session:
                chat_session.ended_at = datetime.now(timezone.utc)
                user_id = chat_session.user_id
                await db.commit()

        # ====== 后台触发 CRM 线索分析（不阻塞主流程） ======
        import asyncio
        try:
            from app.services.crm_event_service import crm_event_service
            asyncio.create_task(
                crm_event_service.handle_conversation_closed(
                    session_id=session_id,
                    user_id=user_id,
                    source=source,
                )
            )
            logger.info(f"[Chat] CRM 分析任务已投递: session={session_id}")
        except Exception as e:
            logger.error(f"[Chat] CRM 任务投递失败: {e}")

        # ====== 后台触发长期记忆提取（不阻塞主流程，仅登录用户） ======
        if user_id:
            try:
                from app.services.memory_service import memory_service
                asyncio.create_task(
                    memory_service.extract_from_session(
                        user_id=user_id,
                        session_id=session_id,
                    )
                )
                logger.info(f"[Chat] 记忆提取任务已投递: session={session_id}, user={user_id}")
            except Exception as e:
                logger.error(f"[Chat] 记忆提取任务投递失败: {e}")

    async def get_user_sessions(self, user_id: int, page: int = 1, page_size: int = 20) -> dict:
        """获取用户的历史会话列表（分页）"""
        db_session = get_session()
        if db_session is None:
            return {"items": [], "total": 0}

        async with db_session as db:
            # 总数
            count_result = await db.execute(
                select(func.count(ChatSession.id)).where(ChatSession.user_id == user_id)
            )
            total = count_result.scalar() or 0

            # 分页查询
            result = await db.execute(
                select(ChatSession)
                .where(ChatSession.user_id == user_id)
                .order_by(desc(ChatSession.started_at))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            sessions = result.scalars().all()

            return {
                "items": [
                    {
                        "id": s.id,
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
            }

    async def get_session_messages(self, session_id: int, page: int = 1, page_size: int = 50) -> list[dict]:
        """获取某个会话的全部消息（支持分页，按时间倒序查再正序返回）"""
        db_session = get_session()
        if db_session is None:
            return []

        async with db_session as db:
            # 分页查询最新消息，时间降序
            result = await db.execute(
                select(ChatMessage)
                .where(ChatMessage.session_id == session_id)
                .order_by(desc(ChatMessage.created_at))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            messages = result.scalars().all()
            
            # 由于聊天界面是瀑布流，最早的在上面，所以把降序查出来的数据反转为正序
            messages.reverse()

            return [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "tokens_used": m.tokens_used,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
                for m in messages
            ]

    async def delete_session(self, session_id: int) -> bool:
        """删除某个会话及其关联的消息"""
        db_session = get_session()
        if db_session is None:
            return False

        from sqlalchemy import delete
        
        async with db_session as db:
            # 先删除消息，防止外键约束报错
            await db.execute(delete(ChatMessage).where(ChatMessage.session_id == session_id))
            # 再删除会话
            result = await db.execute(delete(ChatSession).where(ChatSession.id == session_id))
            await db.commit()
            return result.rowcount > 0

    async def create_share_token(self, session_id: int) -> str | None:
        """为会话生成唯一分享令牌（UUID），如已存在则直接返回"""
        import uuid
        db_session = get_session()
        if db_session is None:
            return None

        async with db_session as db:
            result = await db.execute(
                select(ChatSession).where(ChatSession.id == session_id)
            )
            chat_session = result.scalar_one_or_none()
            if not chat_session:
                return None

            # 如果已经有 share_token，直接复用
            if chat_session.share_token:
                return chat_session.share_token

            token = str(uuid.uuid4())
            chat_session.share_token = token
            await db.commit()
            logger.info(f"[Chat] 会话分享令牌已生成: session={session_id}, token={token}")
            return token

    async def get_session_by_share_token(self, token: str) -> dict | None:
        """凭分享令牌获取会话信息及全部消息（公开只读）"""
        db_session = get_session()
        if db_session is None:
            return None

        async with db_session as db:
            result = await db.execute(
                select(ChatSession).where(ChatSession.share_token == token)
            )
            chat_session = result.scalar_one_or_none()
            if not chat_session:
                return None

            # 查询所有消息
            msg_result = await db.execute(
                select(ChatMessage)
                .where(ChatMessage.session_id == chat_session.id)
                .order_by(ChatMessage.created_at)
            )
            messages = msg_result.scalars().all()

            return {
                "session": {
                    "id": chat_session.id,
                    "scene_id": chat_session.scene_id,
                    "started_at": chat_session.started_at.isoformat() if chat_session.started_at else None,
                    "ended_at": chat_session.ended_at.isoformat() if chat_session.ended_at else None,
                    "message_count": chat_session.message_count,
                },
                "messages": [
                    {
                        "id": m.id,
                        "role": m.role,
                        "content": m.content,
                        "created_at": m.created_at.isoformat() if m.created_at else None,
                    }
                    for m in messages
                ],
            }

    # ====== 统计方法（供 Dashboard 使用） ======

    async def count_sessions(self, since: datetime = None) -> int:
        """统计会话总数"""
        db_session = get_session()
        if db_session is None:
            return 0

        async with db_session as db:
            query = select(func.count(ChatSession.id))
            if since:
                query = query.where(ChatSession.started_at >= since)
            result = await db.execute(query)
            return result.scalar() or 0

    async def count_messages(self, since: datetime = None) -> int:
        """统计消息总数"""
        db_session = get_session()
        if db_session is None:
            return 0

        async with db_session as db:
            query = select(func.count(ChatMessage.id))
            if since:
                query = query.where(ChatMessage.created_at >= since)
            result = await db.execute(query)
            return result.scalar() or 0


# 单例
chat_service = ChatService()

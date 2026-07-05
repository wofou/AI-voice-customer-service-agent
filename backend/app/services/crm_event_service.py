"""
CRM 事件编排服务
负责：对话结束后，串联 标签分析 → 线索沉淀 → 任务创建 完整流程。
此服务被 chat_service.end_session() 以后台任务方式调用，不阻塞主流程。
"""

import logging
from typing import Optional

from sqlalchemy import select

from app.models.user import get_session
from app.models.chat import ChatSession, ChatMessage

logger = logging.getLogger(__name__)


class CrmEventService:
    """CRM 事件编排 —— 对话结束后自动执行线索沉淀全流程"""

    async def handle_conversation_closed(
        self,
        session_id: int,
        user_id: Optional[int] = None,
        source: str = "rtc",
    ) -> None:
        """
        对话结束后的 CRM 自动处理入口。
        流程: 拉取对话 → 标签分析 → 线索沉淀 → 创建跟进任务

        :param session_id: 会话 ID
        :param user_id: 用户 ID（游客为 None）
        :param source: 来源渠道 (rtc / text)
        """
        try:
            logger.info(
                f"[CrmEvent] 开始处理: session={session_id}, "
                f"user={user_id}, source={source}"
            )

            # 1. 拉取对话消息
            messages = await self._fetch_messages(session_id)
            if not messages:
                logger.info(f"[CrmEvent] 会话无消息，跳过: session={session_id}")
                return

            # 过滤：对话轮次太少（少于 2 轮），没有分析价值
            user_msgs = [m for m in messages if m["role"] == "user"]
            if len(user_msgs) < 2:
                logger.info(
                    f"[CrmEvent] 用户发言不足 2 轮，跳过: session={session_id}, "
                    f"user_msgs={len(user_msgs)}"
                )
                return

            # 2. 标签规则分析
            from app.services.crm_tag_service import crm_tag_service
            hits = await crm_tag_service.analyze(messages)

            if not hits:
                logger.info(f"[CrmEvent] 未命中任何标签: session={session_id}")
                return

            # 3. 汇总命中信息
            tag_names = list(set(h["tag_name"] for h in hits))
            evidence_parts = [h["evidence"] for h in hits if h.get("evidence")]
            evidence = " | ".join(evidence_parts)

            # 取 LLM 规则生成的摘要（如果有的话），否则为 None
            summary = next(
                (h["summary"] for h in hits if h.get("summary")),
                None,
            )

            # 规则快照（用于审计追溯）
            rule_snapshot = [
                {"rule_id": h["rule_id"], "rule_type": h["rule_type"], "tag": h["tag_name"]}
                for h in hits
            ]

            # 4. 沉淀线索（幂等，重复 session_id 自动跳过）
            from app.services.crm_lead_service import crm_lead_service
            lead_id = await crm_lead_service.create_lead(
                user_id=user_id,
                session_id=session_id,
                tags=tag_names,
                source=source,
                summary=summary,
                evidence=evidence,
                rule_snapshot=rule_snapshot,
            )

            if lead_id is None:
                # 已存在（幂等去重），不再重复创建任务
                logger.info(f"[CrmEvent] 线索已存在，流程终止: session={session_id}")
                return

            # 5. 为每个命中标签创建跟进任务
            from app.services.crm_task_service import crm_task_service
            for tag_name in tag_names:
                await crm_task_service.create_follow_task(
                    lead_id=lead_id,
                    tag_name=tag_name,
                    summary=summary,
                    evidence=evidence,
                    assignee_id=None,  # 初版不指定负责人，待后续扩展
                )

            logger.info(
                f"[CrmEvent] ✅ 流程完成: session={session_id}, "
                f"lead_id={lead_id}, tags={tag_names}"
            )

        except Exception as e:
            # 后台任务失败不能影响主流程，仅记录日志
            logger.error(
                f"[CrmEvent] ❌ 处理失败: session={session_id}, error={e}",
                exc_info=True,
            )

    # ------------------------------------------------------------------
    # 内部方法：拉取对话消息
    # ------------------------------------------------------------------
    async def _fetch_messages(self, session_id: int) -> list[dict]:
        """
        从数据库拉取指定会话的全部消息（最多取最近 30 条，防止过长）。

        :param session_id: 会话 ID
        :return: [{"role": "user"/"ai", "content": "..."}]
        """
        db_session = get_session()
        if db_session is None:
            return []

        async with db_session as db:
            result = await db.execute(
                select(ChatMessage)
                .where(ChatMessage.session_id == session_id)
                .order_by(ChatMessage.created_at.desc())
                .limit(30)
            )
            messages_db = result.scalars().all()
            # 反转为时间正序
            messages_db.reverse()

            return [
                {
                    "role": m.role,
                    "content": m.content[:500],  # 截断防止单条过长
                }
                for m in messages_db
            ]


# 单例
crm_event_service = CrmEventService()

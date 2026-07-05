"""
人工转接请求数据模型
HandoffRequest — 记录每次 AI→人工 的转接请求，
支持 pending→claimed→resolved/expired 状态机。
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Column, Integer, String, Text, DateTime,
    ForeignKey, Boolean,
)
from sqlalchemy.orm import relationship

from app.models.user import Base


class HandoffRequest(Base):
    """
    人工转接请求表

    状态机:
      pending  → claimed   (客服认领)
      pending  → expired   (超时未处理)
      claimed  → resolved  (客服标记已解决)
    """
    __tablename__ = "handoff_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(
        Integer, ForeignKey("chat_sessions.id"), nullable=True, index=True,
        comment="关联会话ID（可查对话上下文，RTC 场景可能为空）",
    )
    user_id = Column(
        Integer, ForeignKey("users.id"), nullable=True, index=True,
        comment="关联用户ID（游客为NULL）",
    )
    reason = Column(String(500), nullable=False, comment="转接原因（LLM 生成）")
    priority = Column(
        String(20), default="normal", nullable=False,
        comment="优先级: normal / urgent",
    )
    status = Column(
        String(20), default="pending", nullable=False, index=True,
        comment="状态: pending / claimed / resolved / expired",
    )
    claimed_by = Column(
        Integer, ForeignKey("users.id"), nullable=True,
        comment="认领的客服人员 ID",
    )
    claimed_at = Column(DateTime(timezone=True), nullable=True, comment="认领时间")
    resolved_at = Column(DateTime(timezone=True), nullable=True, comment="解决时间")
    room_id = Column(
        String(100), nullable=True, index=True,
        comment="RTC 房间ID（用于在 callback 中匹配活跃转接）",
    )
    task_id = Column(
        String(100), nullable=True,
        comment="RTC 任务ID",
    )
    note = Column(Text, nullable=True, comment="客服处理备注")
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="创建时间",
    )

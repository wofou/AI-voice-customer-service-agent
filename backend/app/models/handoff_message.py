"""
转人工聊天消息数据模型
HandoffMessage — 记录转接期间管理员与用户的实时聊天消息。
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Boolean,
    ForeignKey,
)

from app.models.user import Base


class HandoffMessage(Base):
    """
    转人工聊天消息表

    sender_role:
      - "user"  : 用户发送的消息（来自 RTC callback）
      - "agent" : 管理员发送的消息（来自管理后台）
    """
    __tablename__ = "handoff_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    handoff_id = Column(
        Integer, ForeignKey("handoff_requests.id"), nullable=False, index=True,
        comment="关联的转接请求ID",
    )
    sender_role = Column(
        String(20), nullable=False,
        comment="发送者角色: user / agent",
    )
    content = Column(Text, nullable=False, comment="消息文本")
    is_read = Column(
        Boolean, default=False, nullable=False,
        comment="agent 消息是否已推送给用户（通过 callback SSE 返回）",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="发送时间",
    )

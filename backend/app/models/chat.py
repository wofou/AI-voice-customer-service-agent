"""
对话数据模型
ChatSession — 会话（一次完整对话）
ChatMessage — 消息（会话中的每条消息）
"""

from datetime import datetime, timezone

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from app.models.user import Base


class ChatSession(Base):
    """对话会话表"""
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True, comment="用户ID（游客为NULL）")
    scene_id = Column(String(100), nullable=True, comment="场景ID")
    room_id = Column(String(100), nullable=True, index=True, comment="RTC 房间ID")
    started_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), comment="开始时间")
    ended_at = Column(DateTime(timezone=True), nullable=True, comment="结束时间")
    message_count = Column(Integer, default=0, comment="消息数")
    share_token = Column(String(36), unique=True, nullable=True, index=True, comment="分享令牌（UUID）")

    # 关联
    messages = relationship("ChatMessage", back_populates="session", lazy="selectin")


class ChatMessage(Base):
    """对话消息表"""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=False, index=True, comment="会话ID")
    role = Column(String(20), nullable=False, comment="角色: user / ai")
    content = Column(Text, nullable=False, comment="消息内容")
    tokens_used = Column(Integer, default=0, comment="Token 消耗数")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), comment="发送时间")

    # 关联
    session = relationship("ChatSession", back_populates="messages")

"""
用户长期记忆数据模型
UserMemory — 存储 AI 从对话中提取的用户画像（KV 结构）
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Column, Integer, String, Float, DateTime,
    ForeignKey, UniqueConstraint, Index, Text,
)

from app.models.user import Base


class UserMemory(Base):
    """用户长期记忆（AI 提取的用户画像）"""
    __tablename__ = "user_memories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="用户ID")
    category = Column(String(50), nullable=False, default="general", comment="分类: basic_info / preference / fact / habit")
    key = Column(String(100), nullable=False, comment="记忆键: 如 career, diet, city")
    value = Column(String(500), nullable=False, comment="记忆值: 如 前端程序员, 不吃辣, 杭州")
    source_session_id = Column(Integer, nullable=True, comment="提取来源的会话ID")
    confidence = Column(Float, default=1.0, nullable=False, comment="置信度 0~1")
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="首次记录时间",
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment="最后更新时间",
    )

    # 同一用户同一 key 只保留最新值（Upsert 语义）
    __table_args__ = (
        UniqueConstraint("user_id", "key", name="uq_user_memory_key"),
        Index("ix_user_memory_user_cat", "user_id", "category"),
    )

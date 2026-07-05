"""
关键业务事实模型（BusinessFact）

管理员可配置的"金牌知识"——优先级高于 RAG 检索结果，用于纠正过时或错误的知识库内容。
按意图标签精准注入 LLM 上下文，不浪费无关场景的 token。

示例：
  intent=policy, title=退款政策, content=7天无理由退款，看课不超过100节
"""

from datetime import datetime, timezone

from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime

from app.models.user import Base


class BusinessFact(Base):
    """关键业务事实表"""
    __tablename__ = "business_facts"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # 关联意图（精准注入）
    intent = Column(
        String(50), nullable=False, index=True,
        comment="关联意图(pricing/policy/course_info等)，ALL 表示所有场景注入",
    )

    # 事实内容
    title = Column(String(200), nullable=False, comment="事实标题（管理用）")
    content = Column(Text, nullable=False, comment="事实正文（注入到 LLM 上下文）")

    # 优先级（数字越大越靠前）
    priority = Column(Integer, default=0, comment="优先级（越高越靠前）")

    # 启用/禁用
    is_active = Column(Boolean, default=True, nullable=False, comment="是否启用")

    # 审计
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="创建时间",
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment="更新时间",
    )

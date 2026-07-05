"""
Token 用量数据模型
按用户+日期聚合存储 LLM Token 消耗
"""

from datetime import datetime, timezone, date

from sqlalchemy import Column, Integer, String, Date, DateTime, Index

from app.models.user import Base


class TokenUsage(Base):
    """Token 用量表（按用户+日期聚合）"""
    __tablename__ = "token_usage"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=True, index=True, comment="用户ID（游客为NULL）")
    usage_date = Column(Date, nullable=False, index=True, comment="日期")
    scene_id = Column(String(100), nullable=True, comment="场景ID")
    prompt_tokens = Column(Integer, default=0, comment="输入 Token 数")
    completion_tokens = Column(Integer, default=0, comment="输出 Token 数")
    total_tokens = Column(Integer, default=0, comment="总 Token 数")
    request_count = Column(Integer, default=0, comment="请求次数")
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment="最后更新时间",
    )

    # 复合索引：加速按用户+日期查询
    __table_args__ = (
        Index("ix_token_usage_user_date", "user_id", "usage_date"),
    )

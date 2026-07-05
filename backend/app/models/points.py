"""
积分系统数据模型
PointsAccount     — 用户积分账户（余额）
PointsTransaction — 积分流水（签到/兑换/管理员充值）
CheckinRecord     — 签到记录（防重复 + 连续天数）
"""

from datetime import datetime, timezone, date

from sqlalchemy import (
    Column, Integer, String, Date, DateTime,
    ForeignKey, UniqueConstraint, Index,
)

from app.models.user import Base


class PointsAccount(Base):
    """用户积分账户"""
    __tablename__ = "points_accounts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False, index=True, comment="用户ID")
    balance = Column(Integer, default=0, nullable=False, comment="当前积分余额")
    total_earned = Column(Integer, default=0, nullable=False, comment="累计获得积分")
    total_spent = Column(Integer, default=0, nullable=False, comment="累计消费积分")
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment="最后更新时间",
    )


class PointsTransaction(Base):
    """积分流水"""
    __tablename__ = "points_transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="用户ID")
    amount = Column(Integer, nullable=False, comment="积分变动（正=收入, 负=支出）")
    type = Column(String(20), nullable=False, comment="类型: checkin / exchange / admin_grant")
    memo = Column(String(200), nullable=True, comment="备注说明")
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="记录时间",
    )

    # 复合索引：加速按用户+时间查询流水
    __table_args__ = (
        Index("ix_points_tx_user_time", "user_id", "created_at"),
    )


class CheckinRecord(Base):
    """签到记录"""
    __tablename__ = "checkin_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="用户ID")
    checkin_date = Column(Date, nullable=False, comment="签到日期")
    streak_days = Column(Integer, default=1, nullable=False, comment="当前连续天数")
    points_awarded = Column(Integer, nullable=False, comment="本次获得积分")
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="签到时间",
    )

    # 防止同一用户同一天重复签到
    __table_args__ = (
        UniqueConstraint("user_id", "checkin_date", name="uq_checkin_user_date"),
    )

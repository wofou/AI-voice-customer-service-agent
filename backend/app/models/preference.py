"""
用户偏好数据模型
存储语速、音色、字幕开关等个性化配置
"""

from datetime import datetime, timezone

from sqlalchemy import Column, Integer, Float, String, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from app.models.user import Base


class UserPreference(Base):
    """用户偏好配置表（每个用户一条记录）"""
    __tablename__ = "user_preferences"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
        comment="关联用户 ID"
    )

    # TTS 语音参数
    speed_ratio = Column(Float, default=1.0, nullable=False, comment="语速倍率 (0.5~2.0)")
    pitch_ratio = Column(Float, default=1.0, nullable=False, comment="音调倍率 (0.5~2.0)")
    volume_ratio = Column(Float, default=1.0, nullable=False, comment="音量倍率 (0.5~2.0)")
    voice_type = Column(String(100), default="", nullable=False, comment="TTS 音色标识（空=系统默认）")

    # UI 偏好
    show_subtitle = Column(Boolean, default=True, nullable=False, comment="是否显示字幕")

    # 元数据
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment="最后修改时间"
    )

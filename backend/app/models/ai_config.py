"""
AI 场景配置数据模型
AiConfig — 存储每个 AI 场景的人设、参数、外观配置
支持多场景：每条记录代表一个独立的 AI 角色/场景
"""

from datetime import datetime, timezone

from sqlalchemy import Column, Integer, String, Text, Float, Boolean, DateTime, JSON

from app.models.user import Base


class AiConfig(Base):
    """AI 场景配置表"""
    __tablename__ = "ai_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # === 场景标识 ===
    scene_id = Column(String(50), unique=True, nullable=False, index=True,
                      comment="场景唯一标识（如 default, tech_support）")
    name = Column(String(100), nullable=False,
                  comment="场景名称（前端展示用，如 'AI助手'）")
    bot_name = Column(String(50), default="AiAgent",
                      comment="Bot 标识名")

    # === 外观配置 ===
    icon = Column(Text, nullable=True,
                  comment="Bot 头像 URL")
    welcome_msg = Column(Text, nullable=True,
                         comment="欢迎语（用户首次进入时展示）")

    # === 核心：人设 Prompt ===
    system_prompt = Column(Text, nullable=False,
                           comment="System Prompt（AI 人设的核心定义）")

    # === LLM 参数 ===
    tts_voice = Column(String(100), default="BV001_streaming",
                       comment="TTS 音色标识")
    temperature = Column(Float, default=0.3,
                         comment="LLM 温度参数（0-1，越高越有创造性）")
    max_tokens = Column(Integer, default=4096,
                        comment="最大输出 Token 数")

    # === 功能开关 ===
    enable_tools = Column(Boolean, default=True,
                          comment="是否启用 Function Calling（视频推荐等）")

    # === 策略配置（可选，从数据库动态读取，覆盖硬编码默认值） ===
    intent_strategies = Column(JSON, nullable=True,
                               comment='意图驱动策略 {"pricing": "策略文本", "career": "策略文本", ...}')
    chat_strategies = Column(JSON, nullable=True,
                             comment='对话策略参数 {"chitchat_transition_rounds": 3, "proactive_care_rounds": 6, ...}')

    # === 状态 ===
    is_default = Column(Boolean, default=False,
                        comment="是否为默认场景（全局唯一）")
    is_active = Column(Boolean, default=True,
                       comment="是否启用（停用后不出现在前端）")

    # === 时间戳 ===
    created_at = Column(DateTime(timezone=True),
                        default=lambda: datetime.now(timezone.utc),
                        comment="创建时间")
    updated_at = Column(DateTime(timezone=True),
                        default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc),
                        comment="最后修改时间")

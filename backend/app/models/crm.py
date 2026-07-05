"""
CRM 数据模型
CrmLead       — 线索记录（对话结束时自动沉淀）
CrmFollowTask — 跟进任务（自动创建，关联线索）
CrmTagRule    — 标签判定规则（关键词 / LLM 分类）
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Boolean,
    ForeignKey, JSON, UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.models.user import Base


# ====== 线索记录 ======
class CrmLead(Base):
    """
    CRM 线索表 —— 每次对话结束后，若命中标签规则，则沉淀一条线索。
    session_id 设置唯一约束以实现幂等（同一会话只产生一条线索）。
    """
    __tablename__ = "crm_leads"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id"), nullable=True, index=True,
        comment="关联用户ID（游客为NULL）",
    )
    session_id = Column(
        Integer, ForeignKey("chat_sessions.id"), nullable=False,
        comment="关联会话ID",
    )
    # 命中的标签名列表，存为 JSON 数组，例如 ["AI助手机构", "高意向"]
    tags = Column(JSON, nullable=False, default=list, comment="命中标签列表（JSON数组）")
    source = Column(String(50), nullable=True, comment="来源渠道: rtc / text / api")
    summary = Column(Text, nullable=True, comment="对话摘要（LLM 生成）")
    evidence = Column(Text, nullable=True, comment="判定依据 / 命中证据片段")
    rule_snapshot = Column(JSON, nullable=True, comment="命中的规则快照（可追溯）")
    status = Column(
        String(20), default="pending", nullable=False,
        comment="线索状态: pending / confirmed / rejected",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="创建时间",
    )

    # 关联
    tasks = relationship("CrmFollowTask", back_populates="lead", lazy="selectin")

    __table_args__ = (
        UniqueConstraint("session_id", name="uq_crm_leads_session_id"),
    )


# ====== 跟进任务 ======
class CrmFollowTask(Base):
    """
    CRM 跟进任务 —— 命中线索后自动生成的待办事项。
    与 CrmLead 一对多（一个线索可生成多个任务）。
    """
    __tablename__ = "crm_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    lead_id = Column(
        Integer, ForeignKey("crm_leads.id"), nullable=False, index=True,
        comment="关联线索ID",
    )
    title = Column(String(200), nullable=False, comment="任务标题")
    description = Column(Text, nullable=True, comment="任务描述")
    priority = Column(
        String(20), default="medium", nullable=False,
        comment="优先级: low / medium / high / urgent",
    )
    status = Column(
        String(20), default="todo", nullable=False,
        comment="状态: todo / in_progress / done / cancelled",
    )
    assignee_id = Column(
        Integer, ForeignKey("users.id"), nullable=True,
        comment="负责人ID（NULL=待分配）",
    )
    due_at = Column(DateTime(timezone=True), nullable=True, comment="到期时间")
    completed_at = Column(DateTime(timezone=True), nullable=True, comment="完成时间")
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="创建时间",
    )

    # 关联
    lead = relationship("CrmLead", back_populates="tasks")


# ====== 标签判定规则 ======
class CrmTagRule(Base):
    """
    CRM 标签规则 —— 定义如何判定一次对话命中某个标签。
    支持两种 rule_type：
      - keyword: config_json 中定义关键词列表与匹配阈值
      - llm:     config_json 中定义 Prompt 模板与判定逻辑
    """
    __tablename__ = "crm_tag_rules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tag_name = Column(
        String(100), nullable=False, index=True,
        comment="标签名称（如：AI助手机构）",
    )
    rule_type = Column(
        String(20), nullable=False, default="keyword",
        comment="规则类型: keyword / llm",
    )
    # keyword 示例: {"keywords": ["AI助手", "机构合作", "加盟"], "min_hits": 1}
    # llm     示例: {"prompt_template": "...", "model_override": null}
    config_json = Column(JSON, nullable=False, default=dict, comment="规则配置（JSON）")
    priority = Column(
        Integer, default=0, nullable=False,
        comment="优先级（数值越大越先执行）",
    )
    is_active = Column(Boolean, default=True, nullable=False, comment="是否启用")
    description = Column(String(500), nullable=True, comment="规则描述")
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

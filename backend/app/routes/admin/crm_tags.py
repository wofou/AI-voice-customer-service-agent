"""
CRM 标签规则管理 — 管理后台路由
提供标签规则的 CRUD 操作
"""

import logging
from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from typing import Optional

from sqlalchemy import select, func, desc

from app.models.user import get_session
from app.models.crm import CrmTagRule

logger = logging.getLogger(__name__)
router = APIRouter()


# ====== 请求 / 响应模型 ======
class TagRuleCreateRequest(BaseModel):
    """创建标签规则请求"""
    tag_name: str = Field(..., description="标签名称", max_length=100)
    rule_type: str = Field("keyword", description="规则类型: keyword / llm")
    config_json: dict = Field(default_factory=dict, description="规则配置")
    priority: int = Field(0, description="优先级（越大越先执行）")
    is_active: bool = Field(True, description="是否启用")
    description: Optional[str] = Field(None, description="规则描述")


class TagRuleUpdateRequest(BaseModel):
    """更新标签规则请求"""
    tag_name: Optional[str] = None
    rule_type: Optional[str] = None
    config_json: Optional[dict] = None
    priority: Optional[int] = None
    is_active: Optional[bool] = None
    description: Optional[str] = None


# ====== 路由：标签规则 CRUD ======

@router.get("/api/admin/crm/tag-rules")
async def list_tag_rules(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """获取标签规则列表（分页）"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        count_result = await db.execute(select(func.count(CrmTagRule.id)))
        total = count_result.scalar() or 0

        result = await db.execute(
            select(CrmTagRule)
            .order_by(desc(CrmTagRule.priority), desc(CrmTagRule.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rules = result.scalars().all()

        return {
            "success": True,
            "data": {
                "items": [_rule_to_dict(r) for r in rules],
                "total": total,
                "page": page,
                "page_size": page_size,
            },
        }


@router.post("/api/admin/crm/tag-rules")
async def create_tag_rule(req: TagRuleCreateRequest):
    """创建标签规则"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        rule = CrmTagRule(
            tag_name=req.tag_name,
            rule_type=req.rule_type,
            config_json=req.config_json,
            priority=req.priority,
            is_active=req.is_active,
            description=req.description,
        )
        db.add(rule)
        await db.commit()
        await db.refresh(rule)

        logger.info(f"[CrmAdmin] 标签规则创建: id={rule.id}, tag={req.tag_name}")
        return {"success": True, "data": _rule_to_dict(rule)}


@router.put("/api/admin/crm/tag-rules/{rule_id}")
async def update_tag_rule(rule_id: int, req: TagRuleUpdateRequest):
    """更新标签规则"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        result = await db.execute(
            select(CrmTagRule).where(CrmTagRule.id == rule_id)
        )
        rule = result.scalar_one_or_none()
        if not rule:
            return {"success": False, "error": "规则不存在"}

        # 仅更新传入的字段
        update_fields = req.model_dump(exclude_unset=True)
        for field, value in update_fields.items():
            setattr(rule, field, value)

        await db.commit()
        await db.refresh(rule)

        logger.info(f"[CrmAdmin] 标签规则更新: id={rule_id}, fields={list(update_fields.keys())}")
        return {"success": True, "data": _rule_to_dict(rule)}


@router.delete("/api/admin/crm/tag-rules/{rule_id}")
async def delete_tag_rule(rule_id: int):
    """删除标签规则"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        result = await db.execute(
            select(CrmTagRule).where(CrmTagRule.id == rule_id)
        )
        rule = result.scalar_one_or_none()
        if not rule:
            return {"success": False, "error": "规则不存在"}

        await db.delete(rule)
        await db.commit()

        logger.info(f"[CrmAdmin] 标签规则删除: id={rule_id}")
        return {"success": True, "message": "删除成功"}


# ====== 工具函数 ======
def _rule_to_dict(rule: CrmTagRule) -> dict:
    return {
        "id": rule.id,
        "tag_name": rule.tag_name,
        "rule_type": rule.rule_type,
        "config_json": rule.config_json,
        "priority": rule.priority,
        "is_active": rule.is_active,
        "description": rule.description,
        "created_at": rule.created_at.isoformat() if rule.created_at else None,
        "updated_at": rule.updated_at.isoformat() if rule.updated_at else None,
    }

"""
Admin — 关键业务事实管理 API

CRUD 接口，管理员可实时配置覆盖 RAG 的"金牌知识"。
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from sqlalchemy import select, desc

from app.services.business_fact_service import business_fact_service

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/admin/business-facts")
async def list_business_facts():
    """获取所有业务事实（含不活跃的）"""
    from app.models.user import get_session
    from app.models.business_fact import BusinessFact

    session = get_session()
    if not session:
        return {"items": [], "message": "数据库未配置"}

    async with session as db:
        result = await db.execute(
            select(BusinessFact).order_by(
                desc(BusinessFact.is_active),
                desc(BusinessFact.priority),
                desc(BusinessFact.updated_at),
            )
        )
        facts = result.scalars().all()

        return {
            "items": [
                {
                    "id": f.id,
                    "intent": f.intent,
                    "title": f.title,
                    "content": f.content,
                    "priority": f.priority,
                    "is_active": f.is_active,
                    "created_at": f.created_at.isoformat() if f.created_at else None,
                    "updated_at": f.updated_at.isoformat() if f.updated_at else None,
                }
                for f in facts
            ],
            "total": len(facts),
        }


@router.post("/api/admin/business-facts")
async def create_business_fact(request: Request):
    """创建业务事实"""
    from app.models.user import get_session
    from app.models.business_fact import BusinessFact

    data = await request.json()

    session = get_session()
    if not session:
        return {"success": False, "error": "数据库未配置"}

    async with session as db:
        fact = BusinessFact(
            intent=data.get("intent", "ALL"),
            title=data.get("title", ""),
            content=data.get("content", ""),
            priority=data.get("priority", 0),
            is_active=data.get("is_active", True),
        )
        db.add(fact)
        await db.commit()
        await db.refresh(fact)

        business_fact_service.invalidate_cache()
        logger.info(f"[BusinessFact] 创建: id={fact.id}, intent={fact.intent}, title={fact.title}")

        return {"success": True, "id": fact.id}


@router.put("/api/admin/business-facts/{fact_id}")
async def update_business_fact(fact_id: int, request: Request):
    """更新业务事实"""
    from app.models.user import get_session
    from app.models.business_fact import BusinessFact

    data = await request.json()

    session = get_session()
    if not session:
        return {"success": False, "error": "数据库未配置"}

    async with session as db:
        result = await db.execute(select(BusinessFact).where(BusinessFact.id == fact_id))
        fact = result.scalar_one_or_none()
        if not fact:
            return {"success": False, "error": "事实不存在"}

        for field in ("intent", "title", "content", "priority", "is_active"):
            if field in data:
                setattr(fact, field, data[field])
        fact.updated_at = datetime.now(timezone.utc)

        await db.commit()
        business_fact_service.invalidate_cache()
        logger.info(f"[BusinessFact] 更新: id={fact_id}")

        return {"success": True}


@router.delete("/api/admin/business-facts/{fact_id}")
async def delete_business_fact(fact_id: int):
    """删除业务事实"""
    from app.models.user import get_session
    from app.models.business_fact import BusinessFact

    session = get_session()
    if not session:
        return {"success": False, "error": "数据库未配置"}

    async with session as db:
        result = await db.execute(select(BusinessFact).where(BusinessFact.id == fact_id))
        fact = result.scalar_one_or_none()
        if not fact:
            return {"success": False, "error": "事实不存在"}

        await db.delete(fact)
        await db.commit()
        business_fact_service.invalidate_cache()
        logger.info(f"[BusinessFact] 删除: id={fact_id}, title={fact.title}")

        return {"success": True}

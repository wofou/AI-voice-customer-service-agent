"""
CRM 线索管理 — 管理后台路由
提供线索的查询、状态更新操作
"""

import logging
from fastapi import APIRouter, Query
from typing import Optional

from app.services.crm_lead_service import crm_lead_service

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/admin/crm/leads")
async def list_leads(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    tag: Optional[str] = Query(None, description="按标签名筛选"),
    status: Optional[str] = Query(None, description="按状态筛选: pending / confirmed / rejected"),
):
    """获取线索列表（分页，支持标签和状态筛选）"""
    result = await crm_lead_service.list_leads(
        page=page,
        page_size=page_size,
        tag_filter=tag,
        status_filter=status,
    )
    return {"success": True, "data": result}


@router.get("/api/admin/crm/leads/{lead_id}")
async def get_lead(lead_id: int):
    """获取单个线索详情"""
    from sqlalchemy import select
    from app.models.user import get_session
    from app.models.crm import CrmLead

    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        result = await db.execute(
            select(CrmLead).where(CrmLead.id == lead_id)
        )
        lead = result.scalar_one_or_none()
        if not lead:
            return {"success": False, "error": "线索不存在"}

        return {
            "success": True,
            "data": {
                "id": lead.id,
                "user_id": lead.user_id,
                "session_id": lead.session_id,
                "tags": lead.tags or [],
                "source": lead.source,
                "summary": lead.summary,
                "evidence": lead.evidence,
                "rule_snapshot": lead.rule_snapshot,
                "status": lead.status,
                "created_at": lead.created_at.isoformat() if lead.created_at else None,
            },
        }


@router.put("/api/admin/crm/leads/{lead_id}/status")
async def update_lead_status(lead_id: int, status: str = Query(..., description="目标状态")):
    """更新线索状态: pending → confirmed / rejected"""
    if status not in ("pending", "confirmed", "rejected"):
        return {"success": False, "error": "无效状态，可选: pending / confirmed / rejected"}

    ok = await crm_lead_service.update_status(lead_id, status)
    if not ok:
        return {"success": False, "error": "线索不存在或数据库不可用"}

    return {"success": True, "message": f"状态已更新为 {status}"}

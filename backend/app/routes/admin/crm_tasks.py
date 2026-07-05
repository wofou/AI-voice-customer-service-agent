"""
CRM 跟进任务管理 — 管理后台路由
提供跟进任务的查询、状态流转操作
"""

import logging
from fastapi import APIRouter, Query
from typing import Optional

from app.services.crm_task_service import crm_task_service

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/admin/crm/tasks")
async def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None, description="按状态筛选: todo / in_progress / done / cancelled"),
    priority: Optional[str] = Query(None, description="按优先级筛选: low / medium / high / urgent"),
):
    """获取跟进任务列表（分页）"""
    result = await crm_task_service.list_tasks(
        page=page,
        page_size=page_size,
        status_filter=status,
        priority_filter=priority,
    )
    return {"success": True, "data": result}


@router.put("/api/admin/crm/tasks/{task_id}/status")
async def update_task_status(
    task_id: int,
    status: str = Query(..., description="目标状态"),
):
    """更新任务状态: todo → in_progress → done / cancelled"""
    valid_statuses = ("todo", "in_progress", "done", "cancelled")
    if status not in valid_statuses:
        return {"success": False, "error": f"无效状态，可选: {', '.join(valid_statuses)}"}

    ok = await crm_task_service.update_task_status(task_id, status)
    if not ok:
        return {"success": False, "error": "任务不存在或数据库不可用"}

    return {"success": True, "message": f"任务状态已更新为 {status}"}

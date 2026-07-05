"""
Admin — 反馈管理 API
GET    /api/admin/feedbacks          — 分页列表（支持搜索、类型筛选）
DELETE /api/admin/feedbacks/:index   — 删除单条反馈
GET    /api/admin/feedbacks/stats    — 反馈统计汇总
"""

import logging
from fastapi import APIRouter, Query

from app.services.feedback_service import feedback_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/admin/feedbacks")
async def list_feedbacks(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数"),
    keyword: str = Query("", description="搜索关键词"),
    feedback_type: str = Query("", description="类型筛选: like / dislike / 空=全部"),
):
    """反馈列表（分页、搜索、筛选）"""
    result = feedback_service.get_list(
        page=page,
        page_size=page_size,
        keyword=keyword,
        feedback_type=feedback_type,
    )
    return {"success": True, "data": result}


@router.delete("/api/admin/feedbacks/{index}")
async def delete_feedback(index: int):
    """删除指定行号的反馈记录"""
    ok = feedback_service.delete_by_index(index)
    if ok:
        return {"success": True, "message": "删除成功"}
    return {"success": False, "error": "删除失败，记录不存在或索引无效"}


@router.get("/api/admin/feedbacks/stats")
async def feedbacks_stats():
    """反馈统计汇总"""
    stats = feedback_service.get_stats()
    satisfaction_rate = round(
        stats["like"] / stats["total"] * 100, 1
    ) if stats["total"] > 0 else 0

    return {
        "success": True,
        "data": {
            **stats,
            "satisfaction_rate": satisfaction_rate,
        },
    }

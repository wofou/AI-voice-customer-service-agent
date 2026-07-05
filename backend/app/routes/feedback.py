"""
反馈 API 路由
POST /api/feedback — 接收并存储用户对 AI 回答的点赞/踩反馈
GET  /api/feedback/stats — 查询反馈统计
"""

import logging
from fastapi import APIRouter

from app.models.schemas import FeedbackRequest
from app.services.feedback_service import feedback_service
from app.services.sanitizer import sanitize_text

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/feedback")
async def submit_feedback(req: FeedbackRequest):
    """接收用户反馈（点赞/踩）"""

    # 校验 feedback 值
    if req.feedback not in ("like", "dislike"):
        return {"success": False, "error": "feedback 必须为 'like' 或 'dislike'"}

    try:
        record = feedback_service.save(
            message_text=sanitize_text(req.message_text, max_length=5000),
            feedback=req.feedback,
            room_id=req.room_id,
            user_query=sanitize_text(req.user_query or "", max_length=2000),
        )
        return {"success": True, "record": record}
    except Exception as e:
        logger.error(f"[Feedback API] 保存失败: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/feedback/stats")
async def feedback_stats():
    """查询反馈统计"""
    stats = feedback_service.get_stats()
    return {"success": True, "stats": stats}

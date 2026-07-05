"""
Tool Call 反馈上报路由
POST /api/tool_feedback — 接收前端上报的工具调用结果

前端在以下时机调用此接口：
  - 视频卡片加载失败（onerror）→ status=failed
  - 用户点击视频 → status=clicked
  - 视频卡片展示 30s 未点击 → status=ignored
  - 图片加载失败 → status=failed
"""

import logging
from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.services.tool_feedback_service import tool_feedback_store, FeedbackItem

logger = logging.getLogger(__name__)

router = APIRouter()


class ToolFeedbackRequest(BaseModel):
    """工具反馈请求体"""
    tool_name: str = Field(..., description="工具名称，如 recommend_video / show_image")
    tool_args: dict = Field(default_factory=dict, description="工具调用参数")
    status: str = Field(..., description="执行状态: success / failed / clicked / ignored")
    error_msg: str = Field(default="", description="失败原因")


@router.post("/api/tool_feedback")
async def report_tool_feedback(request: Request, body: ToolFeedbackRequest):
    """接收前端上报的工具调用反馈"""

    # 验证 status 合法性
    valid_statuses = {"success", "failed", "clicked", "ignored"}
    if body.status not in valid_statuses:
        return {"success": False, "error": f"无效的 status，须为: {valid_statuses}"}

    # 从 JWT 中间件获取用户 ID 构建 session_key
    user_id = None
    try:
        user = getattr(request.state, "user", None)
        if user and isinstance(user, dict):
            user_id = user.get("id")
    except Exception:
        pass

    session_key = f"user:{user_id}" if user_id else "anonymous"

    # 记录反馈
    item = FeedbackItem(
        tool_name=body.tool_name,
        tool_args=body.tool_args,
        status=body.status,
        error_msg=body.error_msg,
    )
    tool_feedback_store.record(session_key, item)

    return {"success": True}

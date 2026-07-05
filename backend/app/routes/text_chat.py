"""
文本发送路由
POST /api/send_text — 通过 RTC OpenAPI 将用户文本发送给 AI Agent

工作原理：
  调用火山引擎 RTC OpenAPI 的 UpdateVoiceChat 接口，
  携带 Command=ExternalTextToLLM 指令，将文本传递给正在运行的 AI Agent。
  Agent 收到文本后，通过已有的 LLM 回调流程处理并返回语音+字幕。
"""

import logging
from fastapi import APIRouter

from app.config import settings
from app.models.schemas import SendTextRequest
from app.services.rtc_api import call_rtc_openapi
from app.services.sanitizer import sanitize_text

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/send_text")
async def send_text(request: SendTextRequest):
    """将用户文本通过 RTC UpdateVoiceChat 发送给 AI Agent"""

    if not request.text.strip():
        return {"success": False, "error": "文本内容不能为空"}

    # 输入清洗：HTML 实体编码 + 控制字符过滤 + 长度截断
    safe_text = sanitize_text(request.text, max_length=2000)
    if not safe_text:
        return {"success": False, "error": "文本内容不能为空"}

    # 构建 UpdateVoiceChat 请求体
    # Command: ExternalTextToLLM — 将文本直接发送给 LLM 处理
    request_body = {
        "AppId": settings.RTC_APP_ID,
        "RoomId": request.room_id,
        "TaskId": request.task_id,
        "Command": "ExternalTextToLLM",
        "Message": safe_text,
        "InterruptMode": 1,  # 1=高优先级，立即处理
    }

    result = await call_rtc_openapi("UpdateVoiceChat", request_body)

    # 检查结果
    meta = result.get("ResponseMetadata", {})
    if meta.get("Error"):
        error_info = meta["Error"]
        return {
            "success": False,
            "error": f"{error_info.get('Code', '')}: {error_info.get('Message', '未知错误')}",
            "detail": result,
        }

    return {"success": True, "data": result}

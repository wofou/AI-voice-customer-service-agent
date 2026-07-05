"""
对话打断路由
POST /api/interrupt — 前端主动中断 AI 回答

适用场景：
  - 文字聊天模式下用户点击"停止回答"按钮
  - 调用 RTC UpdateVoiceChat 的 Interrupt 指令中断当前 TTS 播放

注意：RTC 语音场景的打断已通过 InterruptMode=1 在平台层实现，
本接口主要服务于需要显式控制的场景。
"""

import logging
from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.config import settings
from app.services.rtc_api import call_rtc_openapi

logger = logging.getLogger(__name__)

router = APIRouter()


class InterruptRequest(BaseModel):
    """打断请求体"""
    room_id: str = Field(..., description="RTC 房间 ID")
    task_id: str = Field(..., description="RTC 任务 ID")


@router.post("/api/interrupt")
async def interrupt_ai(body: InterruptRequest):
    """
    中断 AI 当前回答。

    通过 RTC UpdateVoiceChat API 发送 Interrupt 指令，
    中断正在进行的 TTS 语音播放和 LLM 流式生成。
    """
    request_body = {
        "AppId": settings.RTC_APP_ID,
        "RoomId": body.room_id,
        "TaskId": body.task_id,
        "Command": "Interrupt",
    }

    result = await call_rtc_openapi("UpdateVoiceChat", request_body)

    # 检查结果
    meta = result.get("ResponseMetadata", {})
    if meta.get("Error"):
        error_info = meta["Error"]
        logger.warning(
            f"[Interrupt] 打断失败: {error_info.get('Code')}: {error_info.get('Message')}"
        )
        return {
            "success": False,
            "error": f"{error_info.get('Code', '')}: {error_info.get('Message', '未知错误')}",
        }

    logger.info(f"[Interrupt] AI 回答已中断: room={body.room_id}, task={body.task_id}")
    return {"success": True}

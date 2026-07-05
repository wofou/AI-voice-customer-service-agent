"""
场景配置路由
POST /getScenes — 获取场景列表 + 签发 RTC Token
每次请求动态生成唯一的 RoomId / UserId / TaskId，实现多用户隔离
场景配置从数据库 ai_configs 表动态加载
"""

import uuid
import logging
from fastapi import APIRouter, Request

from app.config import settings
from app.services.token_service import generate_rtc_token
from app.services.ai_config_service import ai_config_service

logger = logging.getLogger(__name__)

router = APIRouter()


def _gen_session_id() -> str:
    """生成 8 位唯一会话标识"""
    return uuid.uuid4().hex[:8]


@router.post("/getScenes")
async def get_scenes(request: Request):
    """获取场景配置，并签发 RTC Token（每次生成唯一 ID，支持多用户同时访问）"""

    # 从数据库动态读取所有启用的场景
    active_configs = await ai_config_service.get_active_configs()

    scenes_list = []
    for cfg in active_configs:
        # 每个场景独立生成唯一标识
        session_id = _gen_session_id()
        room_id = f"Room_{session_id}"
        user_id = f"User_{session_id}"
        task_id = f"Task_{session_id}"

        # 动态签发 RTC Token
        token = generate_rtc_token(
            app_id=settings.RTC_APP_ID,
            app_key=settings.RTC_APP_KEY,
            room_id=room_id,
            user_id=user_id,
        )
        logger.info(f"新会话: room={room_id}, user={user_id}, scene={cfg.get('scene_id')}")

        scenes_list.append({
            "scene": {
                "id": cfg.get("scene_id", "default"),
                "name": cfg.get("name", "AI 助手"),
                "botName": cfg.get("bot_name", "AiAgent"),
                "icon": cfg.get("icon", "https://lf3-rtc-demo.volccdn.com/obj/rtc-aigc-assets/DoubaoAvatar.png"),
                "welcomeMsg": cfg.get("welcome_msg", ""),
                "ttsVoice": cfg.get("tts_voice", settings.TTS_VOICE_TYPE),
                "isInterruptMode": True,
                "isVision": False,
                "isScreenMode": False,
                "isAvatarScene": None,
                "avatarBgUrl": None,
            },
            "rtc": {
                "AppId": settings.RTC_APP_ID,
                "RoomId": room_id,
                "UserId": user_id,
                "Token": token,
                "TaskId": task_id,
            },
            "VoiceChat": {},
        })

    return {
        "ResponseMetadata": {"Action": "getScenes"},
        "Result": {
            "scenes": scenes_list
        },
    }


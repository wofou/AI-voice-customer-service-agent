"""
RTC OpenAPI 代理路由
POST /proxy?Action=StartVoiceChat|StopVoiceChat
支持从前端接收动态 RoomId / UserId / TaskId，实现多用户隔离
AI 配置（WelcomeMessage、bot_name、tts_voice）从数据库动态加载
"""

import logging
from fastapi import APIRouter, Request

from app.config import settings
from app.services.rtc_api import call_rtc_openapi
from app.services.ai_config_service import ai_config_service
from app.services.preference_service import preference_service
from app.services.auth_service import auth_service
from app.services.voice_context_store import VoiceContext, voice_context_store

logger = logging.getLogger(__name__)

router = APIRouter()


def _to_int_or_none(value) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@router.post("/proxy")
async def proxy(request: Request):
    """代理 RTC OpenAPI 请求（支持多用户动态 ID）"""

    action = request.query_params.get("Action")
    version = request.query_params.get("Version", "2024-12-01")

    # 获取前端数据（sendBeacon 可能发 text/plain，需要兼容）
    try:
        content_type = request.headers.get("content-type", "")
        raw = await request.body()
        if raw:
            import json as _json
            incoming_body = _json.loads(raw)
        else:
            incoming_body = {}
        logger.info(f"[PROXY] Action={action}, ContentType={content_type}, Body={incoming_body}")
    except Exception as e:
        logger.warning(f"[PROXY] Action={action}, Body parse error: {e}")
        incoming_body = {}

    # 从前端传入的动态 ID（由 /getScenes 生成）
    # 如果前端未传入，则使用默认值（向后兼容）
    target_app_id = settings.RTC_APP_ID
    target_room_id = incoming_body.get("RoomId", "ChatRoom01")
    target_user_id = incoming_body.get("UserId", "Huoshan01")
    target_task_id = incoming_body.get("TaskId", "ChatTask01")
    # 前端传入的场景 ID，用于加载对应 AI 配置
    scene_id = incoming_body.get("SceneID", "default")
    session_id = _to_int_or_none(incoming_body.get("SessionID"))

    logger.info(f"[PROXY] 动态ID: Room={target_room_id}, User={target_user_id}, Task={target_task_id}, Scene={scene_id}")

    request_body = {}
    voice_user_id = None

    if action == "StartVoiceChat":
        # 从数据库动态加载 AI 配置（WelcomeMessage、bot_name、tts_voice）
        ai_cfg = await ai_config_service.get_config(scene_id)
        welcome_msg = ai_cfg.get("welcome_msg", "你好，我是AI助手，有什么可以帮你的？")
        bot_name = ai_cfg.get("bot_name", "AiAgent")
        cfg_tts_voice = ai_cfg.get("tts_voice", "")
        logger.info(f"[PROXY] AI配置: bot={bot_name}, welcome={welcome_msg[:30]}..., tts={cfg_tts_voice}")

        # 读取用户偏好（如果已登录）—— /proxy 在 JWT 白名单，需手动解析 Token
        user_speed = 1.0
        user_pitch = 1.0
        user_volume = 1.0
        try:
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[7:]
                payload = auth_service.verify_token(token)
                if payload:
                    uid = int(payload["sub"])
                    voice_user_id = uid
                    prefs = await preference_service.get_preferences(uid)
                    user_speed = prefs.get("speed_ratio", 1.0)
                    user_pitch = prefs.get("pitch_ratio", 1.0)
                    user_volume = prefs.get("volume_ratio", 1.0)
                    # 用户级音色覆盖（优先级：用户偏好 > AI配置 > 系统默认）
                    user_voice = prefs.get("voice_type", "")
                    if user_voice:
                        cfg_tts_voice = user_voice
                    logger.info(f"[PROXY] 用户偏好: uid={uid}, speed={user_speed}, pitch={user_pitch}, vol={user_volume}")
        except Exception as e:
            logger.warning(f"[PROXY] 读取用户偏好失败（使用默认值）: {e}")

        # ASR / TTS 配置从 .env 读取
        asr_app_id = settings.ASR_APP_ID
        asr_cluster = settings.ASR_CLUSTER
        asr_token = settings.ASR_TOKEN
        tts_app_id = settings.TTS_APP_ID
        tts_cluster = settings.TTS_CLUSTER
        # 优先使用数据库配置的 TTS 音色，回退到 .env 默认值
        tts_voice = cfg_tts_voice or settings.TTS_VOICE_TYPE
        tts_token = settings.TTS_TOKEN

        if not asr_app_id or not tts_app_id:
            logger.warning(f"[PROXY] ASR_APP_ID={asr_app_id}, TTS_APP_ID={tts_app_id} - 请在 .env 中配置！")
        if not asr_token or not tts_token:
            logger.warning(f"[PROXY] ASR_TOKEN={'SET' if asr_token else 'EMPTY'}, TTS_TOKEN={'SET' if tts_token else 'EMPTY'} - 如遇认证错误请在 .env 中配置 Token！")

        # 构建 ASR ProviderParams
        asr_params: dict = {
            "Mode": "smallmodel",
            "AppId": asr_app_id,
            "Cluster": asr_cluster,
        }
        if asr_token:
            asr_params["Token"] = asr_token

        # 构建 TTS ProviderParams
        tts_app_config: dict = {
            "appid": tts_app_id,
            "cluster": tts_cluster,
        }
        if tts_token:
            tts_app_config["token"] = tts_token

        request_body = {
            "AppId": target_app_id,
            "RoomId": target_room_id,
            "TaskId": target_task_id,
            "AgentConfig": {
                "TargetUserId": [target_user_id],
                "WelcomeMessage": welcome_msg,
                "UserId": bot_name,
                "EnableConversationStateCallback": True,
            },
            "Config": {
                "ASRConfig": {
                    "Provider": "volcano",
                    "ProviderParams": asr_params,
                },
                "TTSConfig": {
                    "Provider": "volcano",
                    "ProviderParams": {
                        "app": tts_app_config,
                        "audio": {
                            "voice_type": tts_voice,
                            "speed_ratio": user_speed,
                            "pitch_ratio": user_pitch,
                            "volume_ratio": user_volume,
                        },
                    },
                },
                "LLMConfig": {
                    "Mode": "CustomLLM",
                    "Url": f"{settings.SERVER_URL}{settings.APP_PREFIX}/api/chat_callback",
                },
                "InterruptMode": 1,  # 1=可打断，用户开口说话自动中断 AI 回答
            },
        }
    elif action == "StopVoiceChat":
        request_body = {
            "AppId": target_app_id,
            "RoomId": target_room_id,
            "TaskId": target_task_id,
        }
    else:
        request_body = incoming_body

    # 调用公共 RTC OpenAPI 函数（含签名 + 异常处理）
    result = await call_rtc_openapi(action, request_body, version)

    meta = result.get("ResponseMetadata", {}) if isinstance(result, dict) else {}
    has_error = bool(meta.get("Error"))
    if action == "StartVoiceChat" and not has_error:
        voice_context_store.set(
            VoiceContext(
                room_id=target_room_id,
                task_id=target_task_id,
                scene_id=scene_id,
                user_id=voice_user_id,
                session_id=session_id,
                is_trial=voice_user_id is None,
            )
        )
        logger.info(
            f"[PROXY] 语音上下文已登记: room={target_room_id}, task={target_task_id}, "
            f"scene={scene_id}, user={voice_user_id}, session={session_id}"
        )
    elif action == "StopVoiceChat":
        voice_context_store.remove(target_room_id, target_task_id)
        logger.info(f"[PROXY] 语音上下文已清理: room={target_room_id}, task={target_task_id}")

    return result
